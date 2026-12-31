"""Browser regressions with controlled HTTP responses and recorded fixtures.

Requires Python Playwright and Edge (or --browser chromium). Start `pnpm dev`
first, then run this script. It never calls a real language model or writes
production data. Screenshots/results go to the requested output directory.
"""
from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.async_api import async_playwright, expect


CAPABILITIES = {name: True for name in (
    "eventReplay", "contextDiagnostics", "approvals", "toolCatalog",
    "collaborationRepair", "proceduralExperiences", "taskLifecycle",
)}


def thread(name):
    return {"threadId": name, "title": name, "status": "ACTIVE", "taskId": None,
            "createdAt": 1, "updatedAt": 1}


def message(owner, content):
    return {"messageId": owner + "-message", "turnId": owner + "-turn",
            "role": "USER", "content": content, "createdAt": 1}


class MockBridge:
    def __init__(self):
        self.threads = [thread(name) for name in ("thread-A", "thread-B", "thread-C")]
        self.slow_selection = False
        self.pagination = False
        self.cursors = []
        self.running = False
        self.message_inflight = 0
        self.max_message_inflight = 0
        self.job_polls = 0
        self.send_count = 0
        self.active_requests = 0
        self.job_started = asyncio.Event()
        self.disconnected = False

    async def handle(self, route):
        self.active_requests += 1
        try:
            await self._handle(route)
        finally:
            self.active_requests -= 1

    async def _handle(self, route):
        request = route.request
        parsed = urlsplit(request.url)
        path = parsed.path
        query = parse_qs(parsed.query)
        headers = {"Access-Control-Allow-Origin": "http://localhost:5173",
                   "Access-Control-Allow-Headers": "*", "Access-Control-Allow-Methods": "GET, POST, DELETE, OPTIONS"}
        if request.method == "OPTIONS":
            await route.fulfill(status=204, headers=headers)
            return
        if self.disconnected and path != "/api/auth":
            await route.fulfill(status=503, headers=headers, json={"error":"isolated outage"})
            return
        result = {}
        if path == "/api/auth":
            result = {"tokenRequired": False, "protocolVersion": "test"}
        elif path == "/api/meta":
            result = {"executionMode": "single", "protocolVersion": "test", "agentHome": "isolated-test",
                      "capabilities": CAPABILITIES, "needsApiKey": False}
        elif path == "/api/api-key":
            result = {"configured": False, "valid": None}
        elif path == "/api/threads":
            result = {"threads": self.threads}
        elif path.endswith("/resume"):
            result = {"thread": thread(path.split("/")[3])}
        elif path.endswith("/unfinished"):
            result = {"unfinishedTurns": []}
        elif path == "/api/approvals":
            result = {"approvals": []}
        elif path.endswith("/messages"):
            owner = path.split("/")[3]
            if self.running:
                self.message_inflight += 1
                self.max_message_inflight = max(self.max_message_inflight, self.message_inflight)
                await asyncio.sleep(1.4)
                self.message_inflight -= 1
                result = {"messages": [message(owner, "polling question")]}
            else:
                if self.slow_selection and owner == "thread-B":
                    await asyncio.sleep(1.2)
                result = {"messages": [message(owner, owner + "-content")]}
        elif path == "/api/events":
            after = int(query.get("afterSequence", [0])[0])
            self.cursors.append(after)
            if self.pagination:
                events = [{"event_id": f"e-{n}", "sequence": n, "created_at": n,
                           "event_type": "thread.resumed", "payload": {}} for n in range(1, 1001)]
                events.append({"event_id": "final", "sequence": 1001, "created_at": 1001,
                               "turn_id": "thread-A-turn", "event_type": "turn.completed",
                               "payload": {"status": "SUCCESS", "warnings": ["last-page-visible"]}})
                page = [item for item in events if item["sequence"] > after][:1000]
            else:
                page = []
            result = {"events": page, "nextSequence": page[-1]["sequence"] if page else after}
        elif path.endswith("/turns"):
            self.running = True
            self.send_count += 1
            self.job_started.set()
            await asyncio.sleep(0.2)
            result = {"jobId": "test-job", "kind": "turn", "acceptedAt": 1}
        elif path == "/api/jobs/test-job":
            self.job_polls += 1
            result = {"jobId": "test-job", "state": "SUCCEEDED" if self.job_polls >= 2 else "RUNNING"}
        else:
            raise AssertionError(f"Unexpected test request: {request.method} {path}")
        await route.fulfill(status=200, headers=headers, json=result)


async def mock_page(browser, base):
    context = await browser.new_context(viewport={"width": 1440, "height": 1000})
    page = await context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    mock = MockBridge()
    await page.route("http://127.0.0.1:8787/api/**", mock.handle)
    await page.clock.install()
    await page.goto(base)
    await expect(page.get_by_text("thread-A-content", exact=True)).to_be_visible()
    return context, page, mock, errors


async def regressions(browser, base, output):
    checks = []
    context, page, mock, errors = await mock_page(browser, base)
    try:
        composer = page.locator("textarea")
        await composer.fill("中文选字")
        await composer.dispatch_event("keydown", {"key": "Enter", "isComposing": True, "keyCode": 229})
        await expect(composer).to_have_value("中文选字")
        assert mock.send_count == 0
        checks.append("IME candidate Enter does not send")
        await page.locator("input[type=file]").set_input_files({"name":"bad.json","mimeType":"application/json","buffer":b"{bad"})
        await expect(page.get_by_text("文件不是合法的 JSON", exact=True).first).to_be_visible()
        assert not errors, errors
        checks.append("invalid import shows error without unhandled rejection")
        mock.slow_selection = True
        await page.locator('.thread-item[title="thread-B"]').click()
        await page.locator('.thread-item[title="thread-C"]').click()
        await expect(page.get_by_text("thread-C-content", exact=True)).to_be_visible()
        # Wait for the earlier response before checking that it was discarded.
        await asyncio.sleep(1.4)
        await expect(page.get_by_text("thread-B-content", exact=True)).to_have_count(0)
        checks.append("late response from previous thread is discarded")
        await composer.fill("polling question")
        await composer.press("Enter")
        await asyncio.wait_for(mock.job_started.wait(), 3)
        await expect(composer).to_be_enabled(timeout=15000)
        assert mock.max_message_inflight == 1, mock.max_message_inflight
        assert mock.send_count == 1
        assert mock.job_polls == 2
        checks.append("slow polling is serial and submits once")
        assert not errors, errors
        mock.running = False
        await page.get_by_role("button", name="数据源：桥接", exact=True).click()
        await expect(page.get_by_role("button", name="数据源：回放", exact=True)).to_be_visible()
        await page.get_by_role("button", name="数据源：回放", exact=True).click()
        await expect(page.get_by_text("thread-A-content", exact=True)).to_be_visible()
        await expect(page.get_by_text("thread-C-content", exact=True)).to_have_count(0)
        checks.append("source switch replaces previous conversation state")
        mock.running = False
        mock.disconnected = True
        await page.clock.fast_forward(15000)
        await expect(page.get_by_role("button", name="后端未连接", exact=True)).to_be_visible()
        mock.disconnected = False
        await page.get_by_role("button", name="后端未连接", exact=True).click()
        await expect(page.get_by_text("thread-A-content", exact=True)).to_be_visible()
        await expect(page.get_by_role("button", name="后端未连接", exact=True)).to_have_count(0)
        checks.append("connection recovery remounts data and clears old error")
        assert not errors, errors
    finally:
        await context.close()

    context, page, mock, errors = await mock_page(browser, base)
    try:
        mock.pagination = True
        await page.reload()
        await expect(page.get_by_text("last-page-visible")).to_be_visible()
        assert 1000 in mock.cursors
        checks.append("history drains more than 1000 events")
        assert not errors, errors
        await page.screenshot(path=str(output / "regression-pagination.png"))
    finally:
        await context.close()
    return checks


async def fixture_matrix(browser, base, output):
    context = await browser.new_context(viewport={"width":1440,"height":1000})
    page = await context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    await page.goto(base + "?src=fixture")
    await expect(page.get_by_role("button", name="数据源：回放", exact=True)).to_be_visible()
    records = []
    for width in (390, 768, 1024, 1440):
        await page.set_viewport_size({"width":width,"height":1000})
        for label in ("对话", "记忆", "证据", "任务", "协作", "治理", "上下文"):
            await page.get_by_role("navigation", name="主导航").get_by_role("button", name=label, exact=True).click()
            await page.wait_for_timeout(120)
            dimensions = await page.evaluate("({viewport:innerWidth,document:document.documentElement.scrollWidth,main:document.querySelector('main')?.getBoundingClientRect().width})")
            assert dimensions["document"] <= width + 1, (width, label, dimensions)
            if width <= 900:
                overflow = await page.locator('.responsive-split').evaluate_all("els => els.flatMap(el => [...el.children].filter(child => child.getBoundingClientRect().right > innerWidth + 1).map(child => child.tagName))")
                assert not overflow, (width, label, overflow)
            if width in (390, 1440):
                await page.screenshot(path=str(output / f"fixture-{width}-{label}.png"))
            records.append({"width":width,"page":label,"dimensions":dimensions})
    assert not errors, errors
    await context.close()
    return {"cases":records,"page_errors":errors}


async def main(args):
    args.output.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, channel="msedge" if args.browser == "edge" else None)
        report = {"kind":"controlled-browser-regressions-and-recorded-fixtures", "browser":browser.version,
                  "real_provider":False}
        try:
            report["regressions"] = await regressions(browser, args.base_url, args.output)
            report["fixture_matrix"] = await fixture_matrix(browser, args.base_url, args.output)
            report["passed"] = True
        except Exception as exc:
            report["passed"] = False
            report["error"] = str(exc)
            raise
        finally:
            (args.output / "browser.json").write_text(json.dumps(report, ensure_ascii=False, indent=2),encoding="utf-8")
            await browser.close()
    print(json.dumps({"passed":True,"regressions":len(report["regressions"]),"fixture_viewports":len(report["fixture_matrix"]["cases"])}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://localhost:5173/")
    parser.add_argument("--browser", choices=("edge", "chromium"), default="edge")
    parser.add_argument("--output", type=Path, required=True)
    asyncio.run(main(parser.parse_args()))
