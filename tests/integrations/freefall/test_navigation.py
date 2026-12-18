"""Explicit website commands launch through Windows instead of asking a model for keystrokes."""

import json

import pytest

from integrations.freefall.desktop.navigation import parse_navigation
from integrations.freefall.desktop.evidence import Evidence
from integrations.freefall.desktop.runtime import Runtime
from tools.mcp.elicitation import current_form_asker


@pytest.mark.parametrize("text,browser", [("open github on chrominuim", "chromium"),
    ("Open https://github.com in Chromium", "chromium"), ("visit github.com", "default"),
    ("please open github using Google Chrome", "chrome")])
def test_explicit_navigation_is_recognized(text, browser):
    plan = parse_navigation(text)
    assert plan.url == "https://github.com/" and plan.browser == browser


@pytest.mark.parametrize("text", ["open github and delete my repository", "open github then send a message",
    "open file:///C:/secret", "tell me how to open github", "open https://user:password@github.com"])
def test_compound_or_unsafe_requests_are_not_native_shortcuts(text):
    assert parse_navigation(text) is None


def test_original_failed_request_uses_real_launch_receipt_without_model(monkeypatch):
    events = []
    def forbidden_agent(**_):
        raise AssertionError("A simple browser opening must not depend on model-generated input")

    runtime = Runtime(lambda event, data: events.append((event, data)), agent_factory=forbidden_agent)
    runtime.selected = {"name": "fixture", "endpoint": "http://127.0.0.1:1234/v1"}
    runtime.mode = "drive"
    calls = []
    def call(name, args):
        calls.append((name, args))
        authorize = current_form_asker()
        answer = authorize([{"qid":"q0", "question":"[open_url] Open https://github.com/ in chromium?", "choices":["Yes","No"]}])
        assert answer["answers"] == {"q0": "Yes"}
        frame = {"frame_id":"opened", "sequence":1, "opened_url":{"url":"https://github.com/", "browser":"chromium"},
                 "desktop":{"foreground":{"process":"chrome.exe", "title":"GitHub - Chromium"}},
                 "results":[{"line":"open_url https://github.com/", "status":"executed"}]}
        return {"content":[{"type":"text", "text":json.dumps(frame)}, {"type":"image", "mimeType":"image/jpeg", "data":"cGl4ZWxz"}]}
    monkeypatch.setattr(runtime, "call_desktop", call)
    chat = runtime.new_chat()["chat"]["id"]
    runtime.send(chat, "open github on chrominuim")
    assert calls == [("desktop_open_url", {"url":"https://github.com/", "browser":"chromium"})]
    assert runtime.chats[chat]["messages"][-1]["text"] == "Opened github.com in Chromium."
    assert runtime.evidence.executed == 1
    assert any(event == "verification" and data["status"] == "browser_opened" for event, data in events)
    runtime.pool.shutdown(wait=True)


@pytest.mark.parametrize("receipt,process,critic_status,verified", [
    (True, "chrome.exe", "complete", True), (False, "chrome.exe", "complete", False),
    (True, "msedge.exe", "complete", False), (True, "chrome.exe", "continue", False)])
def test_untitled_browser_needs_native_receipt_and_positive_screen_check(monkeypatch, receipt, process, critic_status, verified):
    from types import SimpleNamespace
    from integrations.freefall.desktop.navigation import check_navigation

    plan = parse_navigation("open github on chrominuim")
    evidence = Evidence("open github on chrominuim", "drive", image="data:image/jpeg;base64,cGl4ZWxz", executed=1)
    evidence.frame = {"desktop":{"foreground":{"process":process, "title":"Untitled - Chromium"}}}
    if receipt:
        evidence.frame["opened_url"] = {"url":plan.url, "browser":plan.browser}
    checks = []
    def critic(model, observed):
        checks.append(observed)
        return {"status":critic_status, "evidence":"Visible URL checked", "next_step":""}
    monkeypatch.setattr("integrations.freefall.desktop.navigation.screen_check", critic)
    runtime = SimpleNamespace(evidence=evidence, stopped=False, selected={}, emit=lambda *_: None)
    missing, visual = check_navigation(runtime, plan)
    assert (missing is None) == verified and visual == verified
    assert bool(checks) == (receipt and process == "chrome.exe")
