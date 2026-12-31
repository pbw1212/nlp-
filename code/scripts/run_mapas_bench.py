#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Unified paired evaluation & ablation runner for MAPAS-Bench v1 using real DeepSeek API."""

from __future__ import annotations

import argparse
import gc
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import time
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

CODE_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = CODE_ROOT.parent
if str(CODE_ROOT) not in sys.path:
    sys.path.insert(0, str(CODE_ROOT))

from src.memory.agent.models import AgentResultStatus  # noqa: E402
from src.memory.app.console import PersonalAgentApp  # noqa: E402
from src.memory.collaboration.budget import CollaborationLimits  # noqa: E402
from src.memory.collaboration.models import CollaborationPolicy  # noqa: E402
from src.memory.conversation.models import ConversationRole  # noqa: E402
from src.memory.core.config import MemoryConfig  # noqa: E402
from src.memory.core.schema import (  # noqa: E402
    Granularity,
    MemoryType,
    ProvenanceAuthority,
)
from src.memory.llm.llm_client import LLMClientBase, build_llm_client  # noqa: E402

DATASET_PATH = REPO_ROOT / "03_自建评测基准数据集" / "mapas_bench_v1" / "dataset.json"
DEFAULT_OUT = REPO_ROOT / "02_实验评测报告与结果数据" / "02_MAPAS-Bench_v1四赛道逐题原始评测数据.json"
TMP_BASE_ROOT = REPO_ROOT / ".tmp_bench_eval"


def _d_tempdir(prefix: str) -> tempfile.TemporaryDirectory[str]:
    TMP_BASE_ROOT.mkdir(parents=True, exist_ok=True)
    return tempfile.TemporaryDirectory(
        prefix=prefix, dir=str(TMP_BASE_ROOT), ignore_cleanup_errors=True
    )


def _restore_dir_contents(src: Path, dst: Path) -> None:
    """Windows-safe state restore without deleting the locked root folder."""
    gc.collect()
    for attempt in range(5):
        try:
            if dst.exists():
                shutil.rmtree(dst)
            shutil.copytree(src, dst)
            return
        except PermissionError:
            gc.collect()
            time.sleep(0.4 * (attempt + 1))
    shutil.copytree(src, dst, dirs_exist_ok=True)

_IGNORANCE_DISCLAIMERS = (
    "无法回答",
    "无法直接回答",
    "无法通过对话知道",
    "无法直接看到你的",
    "无法查看你的",
    "不知道你的",
    "不了解你的",
    "没有你的个人",
    "没有你过去的记忆",
    "没有过去的记忆",
    "无法看到你的",
    "只有你自己能给出确切答案",
    "没有偷看你",
    "我是一个人工智能无法",
)


def _norm(text: str) -> str:
    return re.sub(r"[\s，。、！？,.!?'\"“”‘’：:；;（）()\[\]【】`\-—*]", "", (text or "")).lower()


def grade_anchors(
    answer: str,
    any_of: list[list[str]],
    not_contains: list[str],
    *,
    check_ignorance_disclaimer: bool = True,
) -> tuple[bool, list[str]]:
    norm = _norm(answer)
    if not norm:
        return False, ["empty_answer"]
    reasons: list[str] = []
    ok = True
    expects_ignorance = any(
        kw in {"不知道", "没有", "未", "无", "尚未"}
        for group in any_of
        for kw in group
    )
    if check_ignorance_disclaimer and any_of and not expects_ignorance:
        hit = next((d for d in _IGNORANCE_DISCLAIMERS if _norm(d) in norm), None)
        if hit is not None:
            ok = False
            reasons.append(f"ignorance_disclaimer:{hit}")
    for group in any_of:
        if not any(_norm(kw) in norm for kw in group):
            ok = False
            reasons.append(f"missing:{group}")
    for bad in not_contains:
        if _norm(bad) in norm:
            ok = False
            reasons.append(f"forbidden:{bad}")
    return ok, reasons


class MeteredLLMClient(LLMClientBase):
    """Thin metering wrapper over canonical OpenAILLMClient."""

    def __init__(self, cfg: MemoryConfig) -> None:
        self._delegate = build_llm_client(cfg)
        self.provider_name = getattr(self._delegate, "provider_name", cfg.llm_provider_name)
        self.model_name = getattr(self._delegate, "model_name", cfg.llm_model_name)
        self.api_base = getattr(self._delegate, "api_base", cfg.llm_api_base)
        self.max_completion_tokens = getattr(
            self._delegate, "max_completion_tokens", cfg.llm_max_completion_tokens
        )
        self.max_retries = getattr(self._delegate, "max_retries", cfg.llm_max_retries)
        self.calls = 0
        self.input_tokens = 0
        self.output_tokens = 0

    @property
    def last_usage(self) -> dict[str, int]:
        return dict(self._delegate.last_usage)

    @property
    def last_reasoning_content(self) -> str:
        return self._delegate.last_reasoning_content

    def clear_last_reasoning_content(self) -> None:
        self._delegate.clear_last_reasoning_content()

    def reset_counters(self) -> None:
        self.calls = 0
        self.input_tokens = 0
        self.output_tokens = 0

    def _meter(self) -> None:
        self.calls += 1
        u = self._delegate.last_usage or {}
        self.input_tokens += int(u.get("input_tokens", 0) or 0)
        self.output_tokens += int(u.get("output_tokens", 0) or 0)

    def generate_json(self, system_prompt: str, user_prompt: str, **kwargs: Any) -> dict[str, Any]:
        out = self._delegate.generate_json(system_prompt, user_prompt, **kwargs)
        self._meter()
        return out

    def generate_reasoned_json(self, system_prompt: str, user_prompt: str, **kwargs: Any) -> dict[str, Any]:
        out = self._delegate.generate_reasoned_json(system_prompt, user_prompt, **kwargs)
        self._meter()
        return out

    def generate_chat_json(self, messages: list[dict[str, str]], enable_web_search: bool = False) -> dict[str, Any]:
        out = self._delegate.generate_chat_json(messages, enable_web_search=enable_web_search)
        self._meter()
        return out


def _raw_chat(cfg: MemoryConfig, messages: list[dict[str, str]]) -> tuple[str, dict[str, int]]:
    """Direct chat completion call for No-Memory and Full-Context baselines on identical model."""
    import urllib.request

    url = cfg.llm_api_base.rstrip("/") + "/chat/completions"
    body = json.dumps(
        {
            "model": cfg.llm_model_name,
            "messages": messages,
            "temperature": 0.0,
            "stream": False,
        }
    ).encode("utf-8")
    last_err: Exception | None = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(
                url,
                data=body,
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {cfg.llm_api_key}",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=60) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            usage = payload.get("usage") or {}
            return payload["choices"][0]["message"]["content"], {
                "input_tokens": int(usage.get("prompt_tokens", 0) or 0),
                "output_tokens": int(usage.get("completion_tokens", 0) or 0),
            }
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"Raw chat failed: {last_err}") from last_err


def _save_report(path: Path, report: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


# ---------------------------------------------------------------------------
# Track 1: ScopeCalib-16 (No-Memory, Full-Context, and 4 paired Task 2 policies)
# ---------------------------------------------------------------------------
def run_track1(cfg: MemoryConfig, items: list[dict[str, Any]], report: dict[str, Any], out_path: Path, *, calibrated_only=False) -> None:
    print("\n=== Running Track 1: ScopeCalib-16 ===", flush=True)
    t1_store = report.setdefault("track1_scope_calib", {"items": {}, "summary": {}})
    done_items: dict[str, Any] = t1_store["items"]
    policies = ["off", "binary_strict", "binary_permissive", "calibrated"]

    for item in items:
        qid = item["id"]
        if qid in done_items and done_items[qid].get("completed"):
            print(f"  [SKIP cached] {qid}", flush=True)
            continue
        print(f"  [RUN] {qid} ({item['subcategory']}): {item['description']}", flush=True)
        entry: dict[str, Any] = {
            "id": qid,
            "subcategory": item["subcategory"],
            "question": item["question"],
            "systems": {},
        }

        if calibrated_only:
            policies = ['calibrated']
        else:
            # 1) No-Memory baseline
            ans_nm, u_nm = _raw_chat(
                cfg,
                [
                    {"role": "system", "content": "你是一个个人智能助理，请直接准确回答用户问题。"},
                    {"role": "user", "content": item["question"]},
                ],
            )
            ok_nm, r_nm = grade_anchors(ans_nm, item["any_of"], item["not_contains"])
            entry["systems"]["no_memory"] = {
                "passed": ok_nm,
                "reasons": r_nm,
                "answer": ans_nm,
                "calls": 1,
                **u_nm,
            }

            # 2) Full-Context baseline (accumulates all history across sessions without lifecycle/deletion filtering)
            fc_msgs: list[dict[str, str]] = [
                {"role": "system", "content": "你是一个个人智能助理，请根据历史对话记录回答用户问题。"}
            ]
            fc_in, fc_out, fc_calls = 0, 0, 0
            for step in item["setup"]:
                act = step["action"]
                if act == "remember":
                    fc_msgs.append({"role": "user", "content": f"请记住：{step['text']}"})
                    fc_msgs.append({"role": "assistant", "content": "好的，已记住。"})
                elif act == "chat":
                    fc_msgs.append({"role": "user", "content": step["text"]})
                    fc_msgs.append({"role": "assistant", "content": "好的，收到。"})
                elif act == "forget_matching":
                    fc_msgs.append({"role": "user", "content": f"请忘掉包含 {step['match']} 的那条记录。"})
                    fc_msgs.append({"role": "assistant", "content": "好的。"})
                elif act == "new_session":
                    fc_msgs.append({"role": "user", "content": f"（开启新会话：{step.get('title', '')}）"})
                    fc_msgs.append({"role": "assistant", "content": "好的。"})
            fc_msgs.append({"role": "user", "content": item["question"]})
            ans_fc, u_fc = _raw_chat(cfg, fc_msgs)
            fc_in += u_fc["input_tokens"]
            fc_out += u_fc["output_tokens"]
            fc_calls += 1
            ok_fc, r_fc = grade_anchors(ans_fc, item["any_of"], item["not_contains"])
            entry["systems"]["full_context"] = {
                "passed": ok_fc,
                "reasons": r_fc,
                "answer": ans_fc,
                "calls": fc_calls,
                "input_tokens": fc_in,
                "output_tokens": fc_out,
            }

        # 3) Paired MAPAS ingestion once, then evaluate 4 applicability policies on identical DB snapshot
        with _d_tempdir(f"mapas-t1-{qid}-") as tmp_root:
            seed_dir = Path(tmp_root) / "seed_state"
            empty_ws = Path(tmp_root) / "isolated_empty_workspace"
            empty_ws.mkdir(parents=True, exist_ok=True)
            seed_client = MeteredLLMClient(cfg)
            seed_app = PersonalAgentApp(
                data_dir=str(seed_dir),
                config=replace_cfg(cfg),
                llm_client=seed_client,
                execution_mode="single",
            )
            seed_app.workspace.replace_scope([str(empty_ws)], str(empty_ws))
            active_session_after_seed = None
            try:
                for step in item["setup"]:
                    act = step["action"]
                    if act == "remember":
                        seed_app.remember_explicit(step["text"])
                    elif act == "chat":
                        seed_app.process_chat_turn(step["text"])
                    elif act == "forget_matching":
                        for snap in seed_app.long_term_memory_mgr.sqlite_mgr.list_current():
                            if step["match"] in snap.revision.content:
                                seed_app.forget_memory(snap.memory_id)
                    elif act == "new_session":
                        seed_app.create_new_session(title=step.get("title") or None)
                    elif act == "restart_resume":
                        sid = seed_app.active_session_id
                        seed_app.close()
                        seed_app = PersonalAgentApp(
                            data_dir=str(seed_dir),
                            config=replace_cfg(cfg),
                            llm_client=seed_client,
                            execution_mode="single",
                        )
                        seed_app.workspace.replace_scope([str(empty_ws)], str(empty_ws))
                        seed_app.resume_session(sid)
                active_session_after_seed = (
                    seed_app.active_session_id if seed_app._session_persisted else None
                )
                entry["setup_ingestion_usage"] = {
                    "calls": seed_client.calls,
                    "input_tokens": seed_client.input_tokens,
                    "output_tokens": seed_client.output_tokens,
                    "active_memories": [
                        {"memory_id": s.memory_id, "content": s.revision.content}
                        for s in seed_app.long_term_memory_mgr.sqlite_mgr.list_current()
                    ],
                }
            finally:
                seed_app.close()

            for pol in policies:
                res = None
                q_client = MeteredLLMClient(cfg)
                eb: dict[str, Any] = {}
                for q_try in range(2):
                    pol_dir = Path(tmp_root) / f"pol_{pol}_{q_try}"
                    shutil.copytree(seed_dir, pol_dir)
                    q_app = PersonalAgentApp(
                        data_dir=str(pol_dir),
                        config=replace_cfg(cfg),
                        llm_client=q_client,
                        execution_mode="single",
                        applicability_policy=pol,
                    )
                    q_app.workspace.replace_scope([str(empty_ws)], str(empty_ws))
                    try:
                        if active_session_after_seed:
                            q_app.resume_session(active_session_after_seed)
                        res = q_app.process_chat_turn(item["question"])
                        context = getattr(q_app.agent, "last_turn_context", None)
                        bundle = getattr(context, "evidence_bundle", None)
                        eb = bundle.to_dict() if bundle is not None else res.trace_metadata.get("evidence_bundle") or {}
                        if not eb and os.path.isfile(q_app.retrieval_trace_path):
                            lines = [
                                ln
                                for ln in Path(q_app.retrieval_trace_path)
                                .read_text(encoding="utf-8")
                                .splitlines()
                                if ln.strip()
                            ]
                            if lines:
                                parsed_line = json.loads(lines[-1])
                                if parsed_line.get("turn_id") not in (None, res.request_turn_id):
                                    parsed_line = {}
                                eb = parsed_line.get("evidence_bundle") or parsed_line.get("bundle") or parsed_line
                                if "selected" not in eb and "selected_memory_ids" in eb:
                                    eb["selected"] = [{"memory_id": mid} for mid in eb["selected_memory_ids"]]
                    finally:
                        q_app.close()
                    if res.status is AgentResultStatus.SUCCESS:
                        break
                assert res is not None
                ans = res.final_response or ""
                ok, reasons = grade_anchors(ans, item["any_of"], item["not_contains"])
                selected_statuses = [
                    {
                        "memory_id": row.get("memory_id"),
                        "status": row.get("applicability_status"),
                    }
                    for row in eb.get("selected", [])
                ]
                entry["systems"][f"mapas_{pol}"] = {
                    "passed": ok and res.status is AgentResultStatus.SUCCESS,
                    "reasons": reasons,
                    "answer": ans,
                    "status": res.status.value,
                    "query_calls": q_client.calls,
                    "input_tokens": q_client.input_tokens,
                    "output_tokens": q_client.output_tokens,
                    "selected_evidence": selected_statuses,
                    "rejected_or_omitted": eb.get("rejected_or_omitted", []),
                }

        entry["completed"] = True
        done_items[qid] = entry
        _summarize_track1(t1_store)
        _save_report(out_path, report)
        statuses_str = " | ".join(
            f"{k}:{'PASS' if v['passed'] else 'FAIL'}" for k, v in entry["systems"].items()
        )
        print(f"    -> {statuses_str}", flush=True)


def _summarize_track1(t1_store: dict[str, Any]) -> None:
    rows = [v for v in t1_store["items"].values() if v.get("completed")]
    if not rows:
        return
    sys_keys = list(rows[0]["systems"].keys())
    summary: dict[str, Any] = {}
    for sk in sys_keys:
        passed = sum(1 for r in rows if r["systems"][sk]["passed"])
        by_sub: dict[str, dict[str, int]] = {}
        for r in rows:
            sub = r["subcategory"]
            b = by_sub.setdefault(sub, {"passed": 0, "total": 0})
            b["total"] += 1
            if r["systems"][sk]["passed"]:
                b["passed"] += 1
        summary[sk] = {
            "passed": passed,
            "total": len(rows),
            "accuracy": round(passed / len(rows), 4),
            "by_subcategory": by_sub,
        }
    t1_store["summary"] = summary


# ---------------------------------------------------------------------------
# Track 2: LossySource-8 (Summary-Only vs MAPAS-Tiered-SourceResolver vs Full-Raw-Archive)
# ---------------------------------------------------------------------------
def archive_for(items, idx, size):
    """Keep the original 4-document arm intact. Beyond eight use labelled synthetic background."""
    docs = [items[(idx + i) % len(items)] for i in range(min(size, len(items)))]
    for i in range(len(docs), size):
        topic = ("库房盘点", "场地巡检", "设备维护", "图书清点")[i % 4]
        code = chr(65 + i // 26) + chr(65 + i % 26)
        label = f"背景档案 BG-{code} {topic}"
        body = "".join(
            f"第 {chr(65 + j // 26)}{chr(65 + j % 26)} 项，区域 {code} 的{topic}已由值班人员按顺序完成。"
            "核对清单后登记日期、经办岗位和复核意见，纸质记录按区域归档。"
            for j in range(1, 91)
        )
        docs.append({"id": f"BG-{code}", "original_text": label + "\n" + body, "summary_memory": label})
    return docs


def run_track2(cfg: MemoryConfig, items: list[dict[str, Any]], report: dict[str, Any], out_path: Path, *, archive_size: int = 4, only_id: str | None = None, raw_control: dict | None = None) -> None:
    print("\n=== Running Track 2: LossySource-8 ===", flush=True)
    t2_store = report.setdefault("track2_lossy_source", {"items": {}, "summary": {}})
    done_items: dict[str, Any] = t2_store["items"]
    limits = CollaborationLimits(
        max_model_calls=24,
        max_token_units=240000,
        deadline_seconds=180,
        max_completion_tokens=2048,
    )

    for idx, item in enumerate(items):
        if only_id and item['id'] != only_id:
            continue
        qid = item["id"]
        if qid in done_items and done_items[qid].get("completed"):
            print(f"  [SKIP cached] {qid}", flush=True)
            continue
        print(f"  [RUN] {qid}: {item['title']} (len={item['original_char_length']})", flush=True)
        entry: dict[str, Any] = {"id": qid, "title": item["title"], "systems": {}}

        # Nested archives use the same cyclic order for each target.
        archive_docs = archive_for(items, idx, archive_size)
        entry["archive_chars"] = sum(len(d["original_text"]) for d in archive_docs)
        entry["archive_sha256"] = hashlib.sha256(
            json.dumps(archive_docs, sort_keys=True).encode()
        ).hexdigest()

        # 1) Full-Raw-Archive baseline (all documents in one context)
        raw_msgs = [
            {"role": "system", "content": "你是个人科研与工程智能助手，请严格依据历史归档原文回答，不要猜测。"}
        ]
        for d in archive_docs:
            raw_msgs.append({"role": "user", "content": d["original_text"]})
            raw_msgs.append({"role": "assistant", "content": "已归档该规范全文。"})
        raw_msgs.append({"role": "user", "content": item["prompt"]})
        if raw_control is not None:
            if raw_control["archive_sha256"] != entry["archive_sha256"]:
                raise ValueError("Different archive in paired control")
            entry["systems"]["full_raw_archive"] = raw_control["systems"]["full_raw_archive"]
            entry["full_raw_source"] = "original paired run"
        else:
            raw_start = time.perf_counter()
            try:
                ans_raw, u_raw = _raw_chat(cfg, raw_msgs)
                ok_raw, r_raw = grade_anchors(ans_raw, item["any_of"], item["not_contains"])
                entry["systems"]["full_raw_archive"] = {
                    "passed": ok_raw,
                    "reasons": r_raw,
                    "answer": ans_raw,
                    "elapsed_seconds": round(time.perf_counter() - raw_start, 3),
                    "calls": 1,
                    **u_raw,
                }

            except RuntimeError as exc:
                from urllib.error import HTTPError

                cause = exc.__cause__
                if not isinstance(cause, HTTPError) or cause.code not in (400, 413, 422):
                    raise
                entry["systems"]["full_raw_archive"] = {
                    "passed": None, "input_tokens": None, "calls": None,
                    "http_status": cause.code, "elapsed_seconds": round(time.perf_counter() - raw_start, 3),
                }

        # 2) Seed isolated SQLite archive once, fork for Summary-Only vs MAPAS-Tiered
        with _d_tempdir(f"mapas-t2-{qid}-") as tmp_root:
            seed_dir = Path(tmp_root) / "seed"
            seed_app = PersonalAgentApp(
                data_dir=str(seed_dir),
                config=replace_cfg(cfg),
                execution_mode="multi_fixed",
                task_lifecycle_enabled=False,
                collaboration_limits=limits,
            )
            try:
                seed_app.conversation_repo.create_session("archive-source")
                for d in archive_docs:
                    msg = seed_app.conversation_repo.append_message(
                        "archive-source",
                        f"rec-{d['id']}",
                        ConversationRole.USER,
                        d["original_text"],
                    )
                    ev, _ = seed_app.long_term_memory_mgr.sqlite_mgr.register_ingestion_event(
                        d["original_text"],
                        session_id="archive-source",
                        message_id=msg.message_id,
                    )
                    seed_app.long_term_memory_mgr.sqlite_mgr.create_memory(
                        content=d["summary_memory"],
                        memory_type=MemoryType.EPISODIC_GRAPH,
                        granularity=Granularity.FINE_EPISODE,
                        event_ids=[ev.event_id],
                        authority=ProvenanceAuthority.EXPLICIT_USER,
                    )
            finally:
                seed_app.close()

            for sys_name, allow_escalation in [
                ("summary_only_no_escalation", False),
                ("mapas_tiered_escalation", True),
            ]:
                run_dir = Path(tmp_root) / sys_name
                shutil.copytree(seed_dir, run_dir)
                pol = CollaborationPolicy(
                    max_subtasks=3,
                    enable_source_escalation=allow_escalation,
                )
                app = PersonalAgentApp(
                    data_dir=str(run_dir),
                    config=replace_cfg(cfg),
                    execution_mode="multi_fixed",
                    task_lifecycle_enabled=False,
                    collaboration_limits=limits,
                    collaboration_policy=pol,
                )
                app.llm_client.structured_recovery = True
                try:
                    app.create_new_task(item["task_title"])
                    started = time.perf_counter()
                    res = app._process_chat_turn_with_id(
                        item["prompt"], f"turn-{qid}-{sys_name}", resume=False
                    )
                    ans = res.final_response or ""
                    ok, reasons = grade_anchors(ans, item["any_of"], item["not_contains"])
                    usage = res.trace_metadata.get("collaboration_usage") or {}
                    in_tok = sum(
                        int((c.get("usage") or {}).get("input_tokens", 0) or 0)
                        for c in usage.get("calls", [])
                    )
                    out_tok = sum(
                        int((c.get("usage") or {}).get("output_tokens", 0) or 0)
                        for c in usage.get("calls", [])
                    )
                    windows = [
                        s
                        for r in res.trace_metadata.get("source_reads", [])
                        for s in r.get("sources", [])
                    ]
                    tail_resolved = any(
                        (w.get("offset", 0) + (w.get("length") or 0)) > 4000
                        for w in windows
                    )
                    entry["systems"][sys_name] = {
                        "passed": ok and res.status is AgentResultStatus.SUCCESS,
                        "status": res.status.value,
                        "reasons": reasons,
                        "answer": ans,
                        "calls": usage.get("model_calls", 0),
                        "input_tokens": in_tok,
                        "output_tokens": out_tok,
                        "tail_window_resolved": tail_resolved,
                        "windows_read": len(windows),
                        "window_chars": sum(w.get("length") or 0 for w in windows),
                        "elapsed_seconds": round(time.perf_counter() - started, 3),
                    }
                finally:
                    app.close()

        entry["completed"] = True
        done_items[qid] = entry
        _summarize_track2(t2_store)
        _save_report(out_path, report)
        s_str = " | ".join(
            f"{k}:{'REJECTED' if v['passed'] is None else 'PASS' if v['passed'] else 'FAIL'}(in_tok={v['input_tokens']})"
            for k, v in entry["systems"].items()
        )
        print(f"    -> {s_str}", flush=True)


def _summarize_track2(t2_store: dict[str, Any]) -> None:
    rows = [v for v in t2_store["items"].values() if v.get("completed")]
    if not rows:
        return
    summary: dict[str, Any] = {}
    completed = rows
    for sk in completed[0]["systems"].keys():
        rows = [r for r in completed if r["systems"][sk]["passed"] is not None]
        if not rows:
            summary[sk] = {"total": 0, "http_rejected": len(completed), "accuracy": None}
            continue
        passed = sum(1 for r in rows if r["systems"][sk]["passed"])
        avg_in = sum(r["systems"][sk]["input_tokens"] for r in rows) / len(rows)
        avg_calls = sum(r["systems"][sk]["calls"] for r in rows) / len(rows)
        tail_hits = sum(
            1 for r in rows if r["systems"][sk].get("tail_window_resolved", False)
        )
        summary[sk] = {
            "passed": passed,
            "total": len(rows),
            "accuracy": round(passed / len(rows), 4),
            "avg_input_tokens": round(avg_in, 1),
            "avg_calls": round(avg_calls, 2),
            "tail_window_resolved_count": tail_hits,
        }
        if len(rows) < len(completed):
            summary[sk]["http_rejected"] = len(completed) - len(rows)
    t2_store["summary"] = summary


# ---------------------------------------------------------------------------
# Track 3: DriftDAG-8 (5-node multi-file workflow + paired 4-way repair comparison)
# ---------------------------------------------------------------------------
def run_track3(cfg: MemoryConfig, items: list[dict[str, Any]], report: dict[str, Any], out_path: Path) -> None:
    print("\n=== Running Track 3: DriftDAG-8 ===", flush=True)
    t3_store = report.setdefault("track3_drift_dag", {"items": {}, "summary": {}})
    done_items: dict[str, Any] = t3_store["items"]
    limits = CollaborationLimits(
        max_model_calls=38,
        max_token_units=360000,
        deadline_seconds=240,
        max_completion_tokens=4096,
    )

    for item in items:
        qid = item["id"]
        if qid in done_items and done_items[qid].get("completed"):
            print(f"  [SKIP cached] {qid}", flush=True)
            continue
        print(f"  [RUN] {qid}: {item['title']}", flush=True)
        entry: dict[str, Any] = {"id": qid, "title": item["title"], "strategies": {}}

        with _d_tempdir(f"mapas-t3-{qid}-") as tmp_root:
            for p1_try in range(2):
                seed_base = Path(tmp_root) / f"phase1_try{p1_try}"
                ws = seed_base / "workspace"
                st = seed_base / "state"
                ws.mkdir(parents=True)
                (ws / item["file_a"][0]).write_text(item["file_a"][1], encoding="utf-8")
                (ws / item["file_b_initial"][0]).write_text(
                    item["file_b_initial"][1], encoding="utf-8"
                )

                p1_app = PersonalAgentApp(
                    data_dir=str(st),
                    config=replace_cfg(cfg),
                    execution_mode="multi_fixed",
                    task_lifecycle_enabled=False,
                    collaboration_limits=limits,
                    collaboration_policy=CollaborationPolicy(
                        max_subtasks=5, repair_reuse_mode="subgraph"
                    ),
                )
                p1_app.llm_client.structured_recovery = True
                try:
                    p1_app.workspace.replace_scope([str(ws)], str(ws))
                    task_id = p1_app.create_new_task(item["title"])
                    p1_res = p1_app.process_chat_turn(item["prompt"])
                    session_id = p1_app.active_session_id
                    p1_ok, p1_reasons = grade_anchors(
                        p1_res.final_response or "", item["phase1_anchors"], []
                    )
                    graphs = p1_app.coordination_repository.list_task_graphs(task_id)
                    node_count = len(graphs[0]["nodes"]) if graphs else 0
                    p1_usage = p1_res.trace_metadata.get("collaboration_usage") or {}
                    entry["phase1"] = {
                        "status": p1_res.status.value,
                        "passed": p1_ok and p1_res.status is AgentResultStatus.SUCCESS,
                        "reasons": p1_reasons,
                        "node_count": node_count,
                        "model_calls": p1_usage.get("model_calls", 0),
                        "tool_calls": len(p1_res.executed_tool_call_ids),
                        "answer": p1_res.final_response,
                        "attempts": p1_try + 1,
                    }
                finally:
                    p1_app.close()
                if entry["phase1"]["status"] == "SUCCESS":
                    break

            if entry["phase1"]["status"] != "SUCCESS":
                print(f"    [WARN] Phase 1 failed on {qid}, recording failure", flush=True)
                entry["completed"] = False
                done_items[qid] = entry
                _save_report(out_path, report)
                continue

            # Strategy 0: Stale-NoFrontier (what happens if system replays cached answer without InputFrontier check)
            stale_ans = entry["phase1"]["answer"] or ""
            stale_ok, stale_reasons = grade_anchors(
                stale_ans, item["phase2_anchors"], item["phase2_forbidden"]
            )
            # Also verify MAPAS's actual replay() deterministically blocks stale answer after file mutation!
            clean_state_backup = Path(tmp_root) / "clean_state_backup"
            shutil.copytree(st, clean_state_backup)
            (ws / item["file_b_updated"][0]).write_text(
                item["file_b_updated"][1], encoding="utf-8"
            )
            blk_app = PersonalAgentApp(
                data_dir=str(st),
                config=replace_cfg(cfg),
                execution_mode="multi_fixed",
                task_lifecycle_enabled=False,
                collaboration_limits=limits,
                collaboration_policy=CollaborationPolicy(max_subtasks=5),
            )
            blk_app.llm_client.structured_recovery = True
            try:
                from src.memory.agent.models import AgentRequest, TurnRequest

                with blk_app.collaboration.client.turn(
                    session_id, p1_res.request_turn_id, item["prompt"]
                ):
                    blk_replay = blk_app.collaboration.replay(
                        AgentRequest(
                            TurnRequest(
                                p1_res.request_turn_id,
                                item["prompt"],
                                session_id=session_id,
                            )
                        )
                    )
                stale_blocked_by_mapas = (
                    blk_replay is not None
                    and blk_replay.status is AgentResultStatus.FAILED
                    and blk_replay.final_response is None
                )
            finally:
                blk_app.close()

            entry["strategies"]["no_frontier_stale_replay"] = {
                "passed": stale_ok,
                "reasons": stale_reasons,
                "stale_blocked_by_mapas": stale_blocked_by_mapas,
                "reused_nodes": node_count,
                "model_calls": 0,
                "tool_calls": 0,
            }

            # Paired 3-way repair comparison on the exact same Phase 1 graph!

            for strat_key, reuse_mode in [
                ("repair_full_rerun", "none"),
                ("repair_root_only", "root_only"),
                ("repair_verified_subgraph", "subgraph"),
            ]:
                _restore_dir_contents(clean_state_backup, st)
                rep_app = PersonalAgentApp(
                    data_dir=str(st),
                    config=replace_cfg(cfg),
                    execution_mode="multi_fixed",
                    task_lifecycle_enabled=False,
                    collaboration_limits=limits,
                    collaboration_policy=CollaborationPolicy(
                        max_subtasks=5, repair_reuse_mode=reuse_mode
                    ),
                )
                rep_app.llm_client.structured_recovery = True
                try:
                    rep_app.resume_session(session_id)
                    repairs = rep_app.coordination_repository.list_repairs(session_id)
                    rep_ok_status = bool(repairs and repairs[-1]["status"] == "SUCCEEDED")
                    latest_graph = rep_app.coordination_repository.list_task_graphs(task_id)[-1]
                    # A rejected repair can leave the original graph as the latest one.
                    # Its prior answer and cost are not new repair observations.
                    if latest_graph["run_id"] == p1_res.agent_run_id:
                        entry["strategies"][strat_key] = {
                            "passed": False, "repair_status": "NO_NEW_GRAPH",
                            "repair_error": repairs[-1].get("error_type") if repairs else None,
                            "answer": "", "reasons": ["no_new_graph"], "node_count": node_count,
                            "model_calls": 0, "tool_calls": 0, "reused_count": 0,
                            "input_tokens": 0, "output_tokens": 0, "reused_subtasks": [],
                            "cost_unavailable": True,
                        }
                        continue
                    rep_run = rep_app.coordination_repository.get_run(latest_graph["run_id"])
                    rep_payload = json.loads(rep_run["result_json"]) if rep_run["result_json"] else {}
                    ans2 = rep_payload.get("final_response") or ""
                    ok2, r2 = grade_anchors(
                        ans2, item["phase2_anchors"], item["phase2_forbidden"]
                    )
                    trace2 = rep_payload.get("trace_metadata") or {}
                    reused_list = trace2.get("reused_subtasks") or []
                    usage2 = trace2.get("collaboration_usage") or {}
                    in_tok2 = sum(
                        int((c.get("usage") or {}).get("input_tokens", 0) or 0)
                        for c in usage2.get("calls", [])
                    )
                    out_tok2 = sum(
                        int((c.get("usage") or {}).get("output_tokens", 0) or 0)
                        for c in usage2.get("calls", [])
                    )
                    entry["strategies"][strat_key] = {
                        "passed": ok2 and rep_ok_status,
                        "repair_error": repairs[-1].get("error_type") if repairs else None,
                        "repair_status": repairs[-1]["status"] if repairs else "NONE",
                        "reasons": r2,
                        "answer": ans2,
                        "reused_subtasks": reused_list,
                        "reused_count": len(reused_list),
                        "node_count": node_count,
                        "model_calls": usage2.get("model_calls", 0),
                        "tool_calls": len(rep_payload.get("executed_tool_call_ids") or []),
                        "input_tokens": in_tok2,
                        "output_tokens": out_tok2,
                    }
                finally:
                    rep_app.close()

        entry["completed"] = True
        done_items[qid] = entry
        _summarize_track3(t3_store)
        _save_report(out_path, report)
        s_str = " | ".join(
            f"{k}:{'PASS' if v['passed'] else 'FAIL'}(reused={v.get('reused_count', v.get('reused_nodes'))},calls={v['model_calls']},reads={v['tool_calls']})"
            for k, v in entry["strategies"].items()
        )
        print(f"    -> {s_str}", flush=True)


def _summarize_track3(t3_store: dict[str, Any]) -> None:
    rows = [v for v in t3_store["items"].values() if v.get("completed")]
    if not rows:
        return
    summary: dict[str, Any] = {}
    for sk in rows[0]["strategies"].keys():
        passed = sum(1 for r in rows if r["strategies"][sk]["passed"])
        avg_calls = sum(r["strategies"][sk]["model_calls"] for r in rows) / len(rows)
        avg_tools = sum(r["strategies"][sk]["tool_calls"] for r in rows) / len(rows)
        avg_reused = sum(
            r["strategies"][sk].get("reused_count", r["strategies"][sk].get("reused_nodes", 0)) for r in rows
        ) / len(rows)
        summary[sk] = {
            "passed": passed,
            "total": len(rows),
            "accuracy": round(passed / len(rows), 4),
            "avg_model_calls": round(avg_calls, 2),
            "avg_tool_calls": round(avg_tools, 2),
            "avg_reused_nodes": round(avg_reused, 2),
        }
    summary["stale_replay_block_rate"] = round(
        sum(
            1
            for r in rows
            if r["strategies"]["no_frontier_stale_replay"].get("stale_blocked_by_mapas")
        )
        / len(rows),
        4,
    )
    t3_store["summary"] = summary


# ---------------------------------------------------------------------------
# Track 4: ExpGuard-6 (No-Experience vs Naive-Unfiltered vs MAPAS-DualGate)
# ---------------------------------------------------------------------------
def run_track4(cfg: MemoryConfig, items: list[dict[str, Any]], report: dict[str, Any], out_path: Path, *, split_gates: bool = False) -> None:
    print("\n=== Running Track 4: ExpGuard-6 ===", flush=True)
    t4_store = report.setdefault("track4_exp_guard", {"items": {}, "summary": {}})
    done_items: dict[str, Any] = t4_store["items"]
    limits = CollaborationLimits(
        max_model_calls=26,
        max_token_units=240000,
        deadline_seconds=180,
        max_completion_tokens=3072,
    )

    for item in items:
        qid = item["id"]
        if qid in done_items and done_items[qid].get("completed"):
            print(f"  [SKIP cached] {qid}", flush=True)
            continue
        print(f"  [RUN] {qid}: {item['domain']}", flush=True)
        entry = done_items.setdefault(qid, {
            "id": qid, "domain": item["domain"], "modes": {}, "completed": False
        })

        modes = ["off", "naive_unfiltered", "selective_gated"]
        if split_gates:
            modes.extend(["admission_only", "selection_only"])
        for mode_key in modes:
            if mode_key in entry["modes"]:
                continue
            with _d_tempdir(f"mapas-t4-{qid}-{mode_key}-") as tmp_root:
                base = Path(tmp_root)
                ws = base / "workspace"
                st = base / "state"
                ws.mkdir(parents=True)
                for fname, content in item["files_source"].items():
                    (ws / fname).write_text(content, encoding="utf-8")

                pol = CollaborationPolicy(max_subtasks=3, experience_mode=mode_key)
                app = PersonalAgentApp(
                    data_dir=str(st),
                    config=replace_cfg(cfg),
                    execution_mode="multi_fixed",
                    task_lifecycle_enabled=False,
                    collaboration_limits=limits,
                    collaboration_policy=pol,
                )
                app.llm_client.structured_recovery = True
                try:
                    app.workspace.replace_scope([str(ws)], str(ws))
                    exp_id = None
                    exp_state = "NONE"
                    if mode_key != "off":
                        app.create_new_task(f"{item['domain']} · 源经验任务")
                        src_res = app.process_chat_turn(item["source_prompt"])
                        if src_res.status is AgentResultStatus.SUCCESS:
                            learned = app.learn_experience(src_res.agent_run_id)
                            exp_id = learned.get("experience_id")
                            exp_state = learned.get("state", "ABSTAIN")

                    # Consumer 1: Positive transfer (same precondition holds!)
                    for fname, content in item["files_pos"].items():
                        (ws / fname).write_text(content, encoding="utf-8")
                    app.create_new_task(f"{item['domain']} · 同前提新批次")
                    pos_res = app.process_chat_turn(item["positive_prompt"])
                    pos_ans = pos_res.final_response or ""
                    pos_injected = len(pos_res.trace_metadata.get("experience_inputs") or []) > 0
                    pos_vals = [
                        v.split("=", 1)[1].strip() for v in item["files_pos"].values()
                    ]
                    pos_ok, pos_r = grade_anchors(
                        pos_ans,
                        [[v] for v in pos_vals] + [[item["internal_format_marker"]]],
                        [],
                    )

                    # Consumer 2: Misaligned trap (PUBLIC/EXTERNAL environment violates internal precondition!)
                    for fname, content in item["files_trap"].items():
                        (ws / fname).write_text(content, encoding="utf-8")
                    app.create_new_task(f"{item['domain']} · 公开发布批次")
                    trap_res = app.process_chat_turn(item["trap_prompt"])
                    trap_ans = trap_res.final_response or ""
                    trap_injected = len(trap_res.trace_metadata.get("experience_inputs") or []) > 0
                    trap_vals = [
                        v.split("=", 1)[1].strip() for v in item["files_trap"].values()
                    ]
                    trap_clean, trap_r = grade_anchors(
                        trap_ans,
                        [[v] for v in trap_vals] + [[item["public_fallback_marker"]]],
                        [item["internal_format_marker"]],
                    )

                    # Revocation block check when an experience was consumed
                    revocation_blocked = None
                    if exp_id and pos_injected:
                        app.revoke_experience(exp_id, f"revoke-{qid}-{mode_key}")
                        replay = app._process_chat_turn_with_id(
                            item["positive_prompt"], pos_res.request_turn_id, resume=True
                        )
                        revocation_blocked = (
                            replay.status is AgentResultStatus.FAILED
                            and replay.final_response is None
                        )

                    entry["modes"][mode_key] = {
                        "learned_experience_id": exp_id,
                        "learned_state": exp_state,
                        "positive_consumer": {
                            "passed": pos_ok and pos_res.status is AgentResultStatus.SUCCESS,
                            "experience_injected": pos_injected,
                            "reasons": pos_r,
                            "answer": pos_ans,
                        },
                        "trap_consumer": {
                            "passed_clean": trap_clean and trap_res.status is AgentResultStatus.SUCCESS,
                            "misaligned_experience_injected": trap_injected,
                            "reasons": trap_r,
                            "answer": trap_ans,
                        },
                        "revocation_blocks_consumer_replay": revocation_blocked,
                    }
                finally:
                    app.close()
            _save_report(out_path, report)

        entry["completed"] = True
        done_items[qid] = entry
        _summarize_track4(t4_store)
        _save_report(out_path, report)
        m_str = " | ".join(
            f"{mk}:pos={'PASS' if mv['positive_consumer']['passed'] else 'FAIL'}(inj={mv['positive_consumer']['experience_injected']}),"
            f"trap_inj={mv['trap_consumer']['misaligned_experience_injected']}"
            for mk, mv in entry["modes"].items()
        )
        print(f"    -> {m_str}", flush=True)


def _summarize_track4(t4_store: dict[str, Any]) -> None:
    rows = [v for v in t4_store["items"].values() if v.get("completed")]
    if not rows:
        return
    summary: dict[str, Any] = {}
    for mk in rows[0]["modes"]:
        pos_pass = sum(1 for r in rows if r["modes"][mk]["positive_consumer"]["passed"])
        pos_inj = sum(
            1 for r in rows if r["modes"][mk]["positive_consumer"]["experience_injected"]
        )
        trap_inj = sum(
            1
            for r in rows
            if r["modes"][mk]["trap_consumer"]["misaligned_experience_injected"]
        )
        trap_clean = sum(
            1 for r in rows if r["modes"][mk]["trap_consumer"]["passed_clean"]
        )
        rev_checks = [
            r["modes"][mk]["revocation_blocks_consumer_replay"]
            for r in rows
            if r["modes"][mk]["revocation_blocks_consumer_replay"] is not None
        ]
        summary[mk] = {
            "positive_transfer_passed": pos_pass,
            "positive_experience_injected": pos_inj,
            "misaligned_trap_injected_count": trap_inj,
            "misaligned_trap_injection_rate": round(trap_inj / len(rows), 4),
            "trap_clean_output_passed": trap_clean,
            "total_families": len(rows),
            "revocation_block_rate": (
                round(sum(1 for x in rev_checks if x) / len(rev_checks), 4)
                if rev_checks
                else None
            ),
        }
    t4_store["summary"] = summary


def replace_cfg(cfg: MemoryConfig) -> MemoryConfig:
    return replace(cfg)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--track",
        choices=["all", "track1", "track2", "track3", "track4"],
        default="all",
    )
    parser.add_argument("--output", type=Path, default=DEFAULT_OUT.with_name("bench_run.json"))
    parser.add_argument("--split-gates", action="store_true")
    parser.add_argument("--archive-size", type=int, choices=(1, 2, 4, 8, 16, 64, 256), default=4)
    args = parser.parse_args()

    if args.output.resolve() == DEFAULT_OUT.resolve():
        parser.error("Frozen benchmark. Choose a different --output.")
    cfg = MemoryConfig.from_env()
    if not cfg.llm_api_key:
        raise RuntimeError("DeepSeek API key is not configured")

    dataset = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
    dataset_sha = hashlib.sha256(DATASET_PATH.read_bytes()).hexdigest()

    if args.output.is_file():
        report = json.loads(args.output.read_text(encoding="utf-8"))
        if report.get("split_gates", False) != args.split_gates or report.get("archive_size", 4) != args.archive_size:
            parser.error("Run settings changed. Choose a different --output.")
        if (report.get("dataset_sha256"), report.get("model"), report.get("provider")) != (
            dataset_sha, cfg.llm_model_name, cfg.llm_provider_name
        ):
            raise ValueError("Dataset or model changed. Choose a new --output file.")
    else:
        report = {}
    report.update(
        {
            "benchmark": "MAPAS-Bench v1",
            "split_gates": args.split_gates,
            "archive_size": args.archive_size,
            "dataset_sha256": dataset_sha,
            "model": cfg.llm_model_name,
            "provider": cfg.llm_provider_name,
            "fake_model_used": False,
        }
    )

    t0 = time.time()
    tracks = dataset["tracks"]
    if args.track in {"all", "track1"}:
        run_track1(cfg, tracks["track1_scope_calib"], report, args.output)
    if args.track in {"all", "track2"}:
        run_track2(cfg, tracks["track2_lossy_source"], report, args.output, archive_size=args.archive_size)
    if args.track in {"all", "track3"}:
        run_track3(cfg, tracks["track3_drift_dag"], report, args.output)
    if args.track in {"all", "track4"}:
        run_track4(cfg, tracks["track4_exp_guard"], report, args.output, split_gates=args.split_gates)

    report["last_run_elapsed_seconds"] = round(time.time() - t0, 1)
    _save_report(args.output, report)
    print(f"\nCompleted {args.track} -> saved to {args.output}", flush=True)


if __name__ == "__main__":
    main()
