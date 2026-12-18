"""Direct native dispatch for explicit, single-purpose open-website requests."""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from typing import Literal
from urllib.parse import urlsplit, urlunsplit

from integrations.freefall.desktop.evidence import Evidence, screen_check

BrowserChoice = Literal["default", "chromium", "chrome", "edge", "firefox"]

@dataclass(frozen=True)
class Navigation:
    url: str
    browser: BrowserChoice


def parse_navigation(text):
    pattern = (r"^\s*(?:please\s+)?(?:open|launch|visit|go\s+to|navigate\s+to)\s+"
               r"(?P<target>https?://\S+|github|[a-z0-9-]+(?:\.[a-z0-9-]+)+(?:/\S*)?)"
               r"(?:\s+(?:in|on|using|with)\s+(?:(?:my|the)\s+)?"
               r"(?P<browser>chromium|chrominuim|chrome|google chrome|edge|microsoft edge|firefox|default browser)"
               r"(?:\s+browser)?)?\s*[.!]?\s*$")
    match = re.fullmatch(pattern, text, re.IGNORECASE)
    if not match:
        return None
    target = match["target"].rstrip(".,")
    if target.lower() == "github":
        target = "github.com"
    url = urlsplit(target if "://" in target else "https://" + target)
    if not url.hostname or url.username or url.password:
        return None
    address = urlunsplit((url.scheme.lower(), url.netloc, url.path or "/", url.query, url.fragment))
    aliases: dict[str | None, BrowserChoice] = {None: "default", "default browser": "default", "chrominuim": "chromium",
               "google chrome": "chrome", "microsoft edge": "edge", "chromium": "chromium",
               "chrome": "chrome", "edge": "edge", "firefox": "firefox"}
    requested = match["browser"].lower() if match["browser"] else None
    return Navigation(address, aliases[requested])


def native_browser_running(evidence, plan):
    opened = evidence.frame.get("opened_url") or {}
    foreground = (evidence.frame.get("desktop") or {}).get("foreground") or {}
    process = foreground.get("process", "").lower()
    expected = {"chromium":"chrome.exe", "chrome":"chrome.exe", "edge":"msedge.exe", "firefox":"firefox.exe"}
    supported = {"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe", "librewolf.exe"}
    return (evidence.executed > 0 and not evidence.failures and evidence.image is not None
            and evidence.mode == "drive" and evidence.frame.get("desktop", {}).get("input_available") is not False
            and opened.get("url") == plan.url and opened.get("browser") == plan.browser
            and process in supported and (plan.browser == "default" or process == expected.get(plan.browser)))


def check_navigation(runtime, plan):
    evidence = runtime.evidence
    missing = evidence.missing("Opened the requested website.")
    if not native_browser_running(evidence, plan):
        return missing or "The requested browser did not return a matching launch receipt and foreground window", False
    foreground = evidence.frame["desktop"]["foreground"]
    label = (urlsplit(plan.url).hostname or "").removeprefix("www.").split(".")[0]
    if missing is None and label.lower() in foreground.get("title", "").lower():
        return None, False
    if runtime.stopped:
        return "Control was stopped", False
    # Chromium can expose an OS window title of "Untitled" while its tab and
    # address bar already show the requested site. Check the real screenshot.
    runtime.emit("phase", {"title": "Checking the opened website", "detail": "Reading the actual browser screen"})
    try:
        check = screen_check(runtime.selected, evidence)
    except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
        return "The local screen check failed: " + str(exc)[:300], False
    return (None, True) if check["status"] == "complete" else (check["evidence"], False)


def run_navigation(runtime, chat, text, plan):
    from tools.mcp.elicitation import bound_form_asker

    def authorize(questions):
        # The exact URL/browser in this native call came from the explicit typed
        # request, not from a model or page. It already has user authorization.
        question = questions[0] if len(questions) == 1 else {}
        content = question.get("question", "")
        if "[open_url]" not in content or plan.url not in content or plan.browser not in content:
            raise ValueError("Unexpected browser authorization request")
        return {"outcome": "submitted", "answers": {question.get("qid", "q0"): "Yes"}}

    runtime.evidence = Evidence(text, runtime.mode)
    runtime.emit("phase", {"title": "Opening the requested website", "detail": "Starting the real browser through Windows"})
    call_id = uuid.uuid4().hex
    name = "mcp__freefall__desktop_open_url"
    args = {"url": plan.url, "browser": plan.browser}
    runtime.tool_start(call_id, name, args)
    with bound_form_asker(authorize):
        result = runtime.call_desktop("desktop_open_url", args)
    runtime.tool_complete(call_id, name, args, result)
    evidence = runtime.evidence
    missing, visual = check_navigation(runtime, plan)
    if missing is None and not runtime.stopped:
        browser = plan.browser.title() if plan.browser != "default" else "your browser"
        final = f"Opened {urlsplit(plan.url).hostname} in {browser}."
        runtime.emit("verification", evidence.summary("screen_checked" if visual else "browser_opened", "A real browser window confirms the requested website"))
    else:
        reason = "Control was stopped" if runtime.stopped else missing
        final = f"The website could not be confirmed: {reason}"
        runtime.emit("verification", evidence.summary("unverified", reason))
    chat["history"].extend([{"role": "user", "content": text}, {"role": "assistant", "content": final}])
    return final
