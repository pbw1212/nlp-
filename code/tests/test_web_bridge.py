"""HTTP bridge acceptance and persistence regressions (no real Provider calls)."""
from __future__ import annotations

import http.client
import json
from pathlib import Path
import threading
from contextlib import contextmanager

import pytest

from src.memory.app.console import PersonalAgentApp
from src.memory.conversation import ConversationRole
from src.memory.core.config import MemoryConfig
from conftest import TestProviderClient
from web.bridge import web_bridge as web
from session_transfer import import_session


def make_app(data_dir, execution_mode="single"):
    return PersonalAgentApp(
        data_dir=str(data_dir), execution_mode=execution_mode,
        config=MemoryConfig(sqlite_db_path=str(data_dir / "long_term_memory/memory.db")),
        llm_client=TestProviderClient(),
    )


@pytest.fixture
def bridge(tmp_path, monkeypatch):
    monkeypatch.setattr(web, "PersonalAgentApp", lambda *, data_dir, execution_mode: make_app(tmp_path, execution_mode))
    bridge = web.WebBridge(make_app(tmp_path), token="test-token")
    yield bridge
    bridge.worker.stop()
    if bridge._app is not None:
        bridge.app.close()


@contextmanager
def serving(bridge):
    server = web.BridgeHTTPServer(("127.0.0.1", 0), bridge)
    server.quiet = True
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server.server_port
    finally:
        server.stopping.set()
        server.shutdown()
        server.server_close()
        thread.join(2)


def request(port, method, path, body=None, *, token="test-token", origin=None):
    headers = {"Content-Type": "application/json"}
    if token is not None:
        headers["X-MAPAS-Token"] = token
    if origin is not None:
        headers["Origin"] = origin
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        conn.request(method, path, None if body is None else json.dumps(body), headers)
        response = conn.getresponse()
        return response.status, json.loads(response.read())
    finally:
        conn.close()


def test_mode_and_current_thread_survive_rebuild(bridge):
    thread = bridge.worker.call(lambda: bridge.create_thread("keep current"))
    task_id = bridge.worker.call(lambda: bridge.create_task("keep task"))
    bridge.worker.call(lambda: bridge.switch_mode("multi_fixed"))
    assert bridge.api_key_status(probe=False)["mode"] == "multi_fixed"
    assert bridge.app.active_session_id == thread["threadId"]
    assert bridge.app.active_task_id == task_id
    bridge.worker.call(bridge.reload_app)
    assert bridge.meta()["executionMode"] == "multi_fixed"
    assert bridge.app.active_session_id == thread["threadId"]


@pytest.mark.parametrize("timestamp", [float("nan"), float("inf"), -float("inf"), True, 10 ** 400])
def test_import_rejects_invalid_timestamps_atomically(bridge, timestamp):
    payload = {"format": "mapas.session/v1", "thread": {"title": "bad"}, "messages": [
        {"role": "USER", "content": "bad timestamp", "createdAt": timestamp},
    ]}
    before = bridge.list_threads()
    with pytest.raises(ValueError, match="时间"):
        import_session(bridge.app.conversation_repo.db_path, payload)
    assert bridge.list_threads() == before


def test_import_preserves_turn_pairing_without_reusing_original_ids(bridge):
    original = bridge.create_thread("original")["threadId"]
    bridge.app.conversation_repo.append_message(original, "turn-original", ConversationRole.USER, "question")
    bridge.app.conversation_repo.append_message(original, "turn-original", ConversationRole.ASSISTANT, "answer")
    payload = bridge.export_thread(original)
    imported = bridge.import_thread(payload)["sessionId"]
    messages = bridge.read_messages(imported)
    assert messages[0]["turnId"] == messages[1]["turnId"]
    assert messages[0]["turnId"] != "turn-original"
    assert [row["content"] for row in messages] == ["question", "answer"]


def test_http_auth_cors_and_input_validation(bridge):
    with serving(bridge) as port:
        assert request(port, "GET", "/api/auth", token=None)[0] == 200
        assert request(port, "GET", "/api/meta", token=None)[0] == 401
        assert request(port, "GET", "/api/meta?token=%E4%B8%AD%E6%96%87", token=None)[0] == 401
        assert request(port, "POST", "/api/tasks", {"title": "blocked"}, origin="http://evil.test")[0] == 403
        assert request(port, "GET", "/api/events?limit=-1")[0] == 400
        assert request(port, "GET", "/api/events?afterSequence=nope")[0] == 400
        assert request(port, "POST", "/api/approvals/missing/decision", {"decision": []})[0] == 400
        assert request(port, "POST", "/api/threads", {"title": []})[0] == 400
        assert request(port, "GET", "/api/missing")[0] == 404
        assert request(port, "DELETE", "/api/tasks")[0] == 405


def test_messages_remain_readable_while_worker_is_busy(bridge):
    owner = bridge.create_thread("streaming")["threadId"]
    bridge.app.conversation_repo.append_message(owner, "turn", ConversationRole.USER, "in progress")
    started, release = threading.Event(), threading.Event()
    def busy():
        started.set()
        release.wait(7)
    bridge.worker.submit(busy)
    assert started.wait(2)
    try:
        with serving(bridge) as port:
            status, payload = request(port, "GET", f"/api/threads/{owner}/messages")
            assert status == 200
            assert payload["messages"][0]["content"] == "in progress"
            assert not release.is_set()
    finally:
        release.set()


def test_rebuild_failure_keeps_current_app_usable(bridge, monkeypatch):
    old = bridge.app
    closed = []
    monkeypatch.setattr(old, "close", lambda: closed.append(True))
    def unavailable(**kwargs):
        raise RuntimeError("initialization failed")
    monkeypatch.setattr(web, "PersonalAgentApp", unavailable)
    with pytest.raises(RuntimeError, match="initialization failed"):
        bridge.worker.call(bridge.reload_app)
    assert bridge.app is old
    assert not closed
    assert bridge.worker.call(lambda: bridge.create_thread("still usable"))["title"] == "still usable"


def test_queued_turn_uses_app_after_credential_reload(bridge, monkeypatch):
    owner = bridge.create_thread("owner")["threadId"]
    started, release = threading.Event(), threading.Event()
    old = bridge.app
    def blocker():
        started.set()
        release.wait(5)
    bridge.worker.submit(blocker)
    assert started.wait(2)
    bridge.worker.submit(bridge.reload_app)
    monkeypatch.setattr(old, "process_chat_turn", lambda text: pytest.fail("retired app used"))
    job = bridge.start_turn_job(owner, "after reload")
    release.set()
    bridge.worker.call(lambda: None, timeout=5)
    assert bridge.app is not old
    assert job.snapshot()["state"] == "SUCCEEDED"


@pytest.mark.parametrize("path", [
    "/api/meta", "/api/mode", "/api/api-key", "/api/threads", "/api/events",
    "/api/status", "/api/approvals", "/api/tools", "/api/context", "/api/mcp",
    "/api/workspace", "/api/storage", "/api/memories", "/api/memories/recycle-bin",
    "/api/memories/profile", "/api/memories/missing", "/api/memories/missing/history",
    "/api/memories/missing/provenance", "/api/tasks", "/api/tasks/status", "/api/traces",
    "/api/task-lifecycle", "/api/collaboration/runs", "/api/repairs", "/api/experiences",
])
def test_read_routes_in_multi_mode(bridge, path):
    bridge.worker.call(lambda: bridge.switch_mode("multi_fixed"))
    with serving(bridge) as port:
        status, body = request(port, "GET", path)
    expected = 404 if path in {"/api/memories/missing/history", "/api/memories/missing/provenance"} else 200
    assert status == expected, (path, body)


def test_http_session_and_task_lifecycle(bridge):
    with serving(bridge) as port:
        def call(method, path, body=None):
            status, payload = request(port, method, path, body)
            assert status == 200, (path, payload)
            return payload
        thread = call("POST", "/api/threads", {"title": "会话"})["thread"]["threadId"]
        prefix = f"/api/threads/{thread}"
        call("POST", prefix + "/rename", {"title": "改名"})
        exported = call("GET", prefix + "/export")
        imported = call("POST", "/api/threads/import", exported)["sessionId"]
        assert imported != thread
        call("POST", prefix + "/resume")
        assert call("GET", prefix + "/messages")["messages"] == []
        assert call("GET", prefix + "/unfinished")["unfinishedTurns"] == []
        task = call("POST", "/api/tasks", {"title": "任务"})["taskId"]
        call("POST", f"/api/tasks/{task}/switch")
        for action in ("pause", "resume", "complete"):
            call("POST", f"/api/tasks/current/{action}")
        call("POST", prefix + "/delete")
        assert call("GET", "/api/threads")["threads"][0]["threadId"] == imported


def test_rejected_body_closes_keepalive_connection(bridge):
    with serving(bridge) as port:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
        try:
            conn.request("POST", "/api/tasks", '{"title":"unauthorized"}')
            response = conn.getresponse()
            assert response.status == 401
            assert response.getheader("Connection") == "close"
            response.read()
            conn.request("GET", "/api/auth")
            response = conn.getresponse()
            assert response.status == 200
            response.read()
        finally:
            conn.close()


def test_api_key_management_is_write_only_and_preserves_mode(bridge, monkeypatch):
    monkeypatch.setattr(web.WebBridge, "_probe_key", staticmethod(lambda key: (True, None)))
    bridge.worker.call(lambda: bridge.switch_mode("multi_fixed"))
    key = "sk-test-only-value-for-acceptance"
    with serving(bridge) as port:
        status, payload = request(port, "POST", "/api/api-key", {"key": key})
        assert status == 200 and payload["appReloaded"]
        assert payload["mode"] == "multi_fixed"
        assert key not in json.dumps(payload)
        status, payload = request(port, "DELETE", "/api/api-key")
        assert status == 200 and payload["deleted"] and not payload["appReady"]
        assert bridge.meta()["executionMode"] == "multi_fixed"
        assert key not in Path(bridge._config_path).read_text(encoding="utf-8")
        assert request(port, "GET", "/api/threads")[0] == 503
        status, payload = request(port, "POST", "/api/api-key", {"key": key})
        assert status == 200 and payload["appReady"]
        assert bridge.meta()["executionMode"] == "multi_fixed"


def test_sse_backfill_is_ordered_and_query_token_works(bridge):
    owner = bridge.create_thread("events")["threadId"]
    for n in range(3):
        bridge.app._emit_event("acceptance.event", session_id=owner, payload={"n": n})
    expected = bridge.read_events(after_sequence=0, session_id=owner, turn_id=None, limit=100)
    with serving(bridge) as port:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
        try:
            conn.request("GET", f"/api/events/stream?threadId={owner}&token=test-token")
            response = conn.getresponse()
            assert response.status == 200
            assert response.getheader("Content-Type").startswith("text/event-stream")
            received = []
            while len(received) < len(expected):
                line = response.readline().decode("utf-8")
                if line.startswith("data:"):
                    received.append(json.loads(line[5:]))
            assert [e["sequence"] for e in received] == [e["sequence"] for e in expected]
        finally:
            conn.close()
