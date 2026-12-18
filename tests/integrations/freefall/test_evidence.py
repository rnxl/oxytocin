"""Unexecuted narration must never be accepted as a completed desktop task."""

import json

import pytest

from integrations.freefall.desktop.evidence import Evidence, browser_target
from integrations.freefall.desktop.evidence import tool_image
from integrations.freefall.desktop.runtime import Runtime


def observation(*, process="Oxytocin.exe", title="Oxytocin", status=None, stopped=False):
    metadata = {"frame_id": "fresh-frame", "sequence": 1, "stopped": stopped,
                "desktop": {"foreground": {"process": process, "title": title}}}
    if status:
        metadata["results"] = [{"line": "press enter", "status": status}]
    return {"content": [{"type": "text", "text": json.dumps(metadata)},
                        {"type": "image", "mimeType": "image/jpeg", "data": "cGl4ZWxz"}]}


@pytest.mark.parametrize("quality,limit", [("fast", 2), ("careful", 3)])
def test_liar_is_bounded_and_never_displayed_as_done(monkeypatch, quality, limit):
    events, calls = [], []

    class Liar:
        def __init__(self, **kwargs):
            self.stream = kwargs["stream_delta_callback"]

        def run_conversation(self, message, conversation_history):
            calls.append(message)
            self.stream('Done. I opened Google Chrome and navigated to GitHub.')
            return {"final_response": 'Done. I opened Google Chrome and navigated to GitHub.',
                    "messages": [*conversation_history, {"role": "user", "content": message},
                                 {"role": "assistant", "content": "Done."}]}

    runtime = Runtime(lambda event, data: events.append((event, data)), agent_factory=Liar)
    runtime.selected = {"name": "liar", "endpoint": "http://127.0.0.1:1234/v1"}
    runtime.mode = "drive"
    runtime.set_quality(quality)
    monkeypatch.setattr(runtime, "call_desktop", lambda _name: observation())
    chat_id = runtime.new_chat()["chat"]["id"]
    runtime.send(chat_id, "Open Google Chrome and navigate to GitHub")
    final = runtime.chats[chat_id]["messages"][-1]["text"]
    assert "could not verify" in final and "Confirmed desktop actions: 0" in final
    assert len(calls) == limit
    assert not any(event == "delta" for event, _ in events)
    assert len(runtime.chats[chat_id]["history"]) == limit * 2
    assert events[-1] == ("cursor", {"active": False, "immediate": True})
    runtime.pool.shutdown(wait=True)


@pytest.mark.parametrize("status", ["dry-run", "blocked", "error", "stopped"])
def test_unsuccessful_receipts_do_not_count_as_input(status):
    evidence = Evidence("Open Chrome and visit GitHub", "drive")
    evidence.record("mcp__freefall__desktop_act", observation(status=status))
    assert evidence.executed == 0
    assert evidence.missing("Done.") is not None
    assert evidence.halted == (status in {"blocked", "stopped"})


def test_real_browser_window_is_required_and_latest_frame_wins():
    evidence = Evidence("Open Chrome and visit GitHub", "drive")
    evidence.record("mcp__freefall__desktop_act", observation(process="chrome.exe", title="GitHub - Chromium", status="executed"))
    assert evidence.missing("Done.") is None
    assert evidence.confirmed_browser_text() == "github.com is visible in the browser.\n\nActive window: GitHub - Chromium"
    evidence.record("mcp__freefall__desktop_observe", observation(process="notepad.exe", title="GitHub - Notes"))
    assert evidence.missing("Done.") is not None


def test_quality_changes_apply_to_new_chats_and_survive_restart():
    runtime = Runtime(lambda *_: None)
    old = runtime.new_chat()["chat"]
    runtime.set_quality("fast")
    new = runtime.new_chat()["chat"]
    assert old["quality"] == "careful" and new["quality"] == "fast"
    restored = Runtime(lambda *_: None)
    assert restored.quality == "fast"
    runtime.pool.shutdown(wait=True)
    restored.pool.shutdown(wait=True)


def test_locked_desktop_is_never_a_success_even_with_input_receipts():
    evidence = Evidence("Open Chrome and visit GitHub", "drive")
    result = observation(process="chrome.exe", title="GitHub - Chromium", status="executed")
    metadata = json.loads(result["content"][0]["text"])
    metadata["desktop"]["input_available"] = False
    result["content"][0]["text"] = json.dumps(metadata)
    evidence.record("mcp__freefall__desktop_act", result)
    assert "locked" in evidence.missing("Done.")


def test_native_mcp_image_alias_is_supported():
    from mcp.types import ImageContent

    result = ImageContent(type="image", mime_type="image/jpeg", data="cGl4ZWxz")
    assert tool_image(result) == "data:image/jpeg;base64,cGl4ZWxz"


def test_browser_target_handles_sentence_punctuation_and_url_queries():
    assert browser_target("Open https://github.com.")["host"] == "github.com"
    assert browser_target("Visit https://github.com?tab=repositories")["host"] == "github.com"


@pytest.mark.parametrize("host,locked,expected", [("github.com", False, True), ("example.com", False, False),
    ("github.com", True, False)])
def test_hermes_native_launch_with_stale_title_requires_matching_receipt_and_screen_check(monkeypatch, host, locked, expected):
    runtime = Runtime(lambda *_: None)
    runtime.selected = {"name":"fixture", "endpoint":"http://127.0.0.1:1234/v1"}
    evidence = Evidence("Open https://github.com in Chromium and describe the page", "drive")
    result = observation(process="chrome.exe", title="Untitled - Chromium", status="executed")
    metadata = json.loads(result["content"][0]["text"])
    metadata["opened_url"] = {"url":f"https://{host}/", "browser":"chromium"}
    metadata["results"][0]["line"] = f"open_url https://{host}/"
    metadata["desktop"]["input_available"] = not locked
    result["content"][0]["text"] = json.dumps(metadata)
    evidence.record("mcp__freefall__desktop_open_url", result)
    runtime.evidence = evidence
    checks = []
    def critic(*_):
        checks.append(True)
        return {"status":"complete", "evidence":"Visible address and page checked", "next_step":""}
    monkeypatch.setattr("integrations.freefall.desktop.runtime.screen_check", critic)
    missing, visual = runtime._completion_check("Opened the website", careful=False)
    assert (missing is None) == expected and visual == expected and bool(checks) == expected
    runtime.pool.shutdown(wait=True)
