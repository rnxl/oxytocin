"""Chat, discovery and human input for the native app. No alternate agent loop."""

from __future__ import annotations

import json
import logging
import socket
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path
from urllib.parse import urlsplit

from hermes_cli.config_store import ConfigStore
from hermes_constants import get_hermes_home
from integrations.freefall import discovery
from integrations.freefall.advisor import cache
from integrations.freefall.advisor.preferences import Preferences
from integrations.freefall.advisor.service import activate, compare
from integrations.freefall.desktop.evidence import Evidence, action_requested, claims_execution, screen_check, tool_image
from integrations.freefall.desktop.navigation import parse_navigation, run_navigation


class Runtime:
    def __init__(self, emit, *, agent_factory=None):
        self.emit = emit
        self.agent_factory = agent_factory
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="hermes-chat")
        self.agent = None
        self.agent_chat = None
        self.busy = False
        self.stopped = False
        self.selected = None
        self.models = []
        self.available_models = []
        self.mode = "dry-run"
        self.pending = {}
        self.lock = threading.RLock()
        self.folder = get_hermes_home() / "freefall-desktop"
        self.folder.mkdir(parents=True, exist_ok=True)
        self.chats = self._load()
        settings_file = self.folder / "settings.json"
        self.quality = json.loads(settings_file.read_text(encoding="utf-8")).get("quality", "careful") if settings_file.exists() else "careful"
        self.evidence = None
        self.output_chunks = []
        self.acting = False
        self.advisor_cancel = threading.Event()
        preferences_file = self.folder / "advisor-preferences.json"
        self.model_preferences = Preferences.parse(json.loads(preferences_file.read_text(encoding="utf-8"))) if preferences_file.exists() else None
        self.advice = None

    def _load(self):
        path = self.folder / "chats.json"
        if not path.exists():
            return {}
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Saved chat file is invalid")
        return data

    def save(self):
        with self.lock:
            temporary = self.folder / "chats.next"
            temporary.write_text(json.dumps(self.chats, ensure_ascii=False), encoding="utf-8")
            temporary.replace(self.folder / "chats.json")

    def public_chats(self):
        return [{k: v for k, v in chat.items() if k != "history"} for chat in self.chats.values()]

    def state(self):
        return {"computer": socket.gethostname(), "busy": self.busy, "stopped": self.stopped,
                "mode": self.mode, "quality": self.quality, "selected": self.selected, "models": self.models, "chats": self.public_chats(),
                "model_preferences": asdict(self.model_preferences) if self.model_preferences else None, "advice": self.advice}

    def start_job(self, fn, *args):
        with self.lock:
            if self.busy:
                raise ValueError("Finish or stop the current task first")
            self.busy = True
        self.emit("state", self.state())

        def run():
            try:
                fn(*args)
            except Exception as exc:
                logging.getLogger(__name__).exception("App task failed")
                self.emit("error", {"message": str(exc)[:1500]})
            finally:
                self.busy = False
                self.emit("state", self.state())

        self.pool.submit(run)
        return {"accepted": True}

    def scan(self, networks=None):
        from tools.mcp.manager import discover_mcp_tools

        self.advisor_cancel.clear()
        self.emit("discovery", {"phase": "searching", "message": "Looking for model servers on your network"})
        discover_mcp_tools(allowed_mcp_names=["freefall"])
        subnets = discovery.connected_networks() if not networks else networks
        found = discovery.discover(subnets)
        self.available_models = found
        self.models = [asdict(model) for model in found]
        self.emit("models", {"models": self.models, "networks": subnets})
        if not self.model_preferences:
            self.emit("discovery", {"phase": "preference_required", "message": "Which model style do you prefer?",
                                    "detail": "Choose Standard, Abliterated or Either before comparing models"})
            return
        saved = cache.read(self.folder, self.model_preferences, found)
        if saved and not self.advisor_cancel.is_set():
            self.advice = saved
            self.models = saved["results"]
            chosen = saved.get("manual_selected") or saved.get("selected")
            if chosen:
                fields = discovery.Model.__dataclass_fields__
                fresh = discovery.verify(discovery.Model(**{k: v for k, v in chosen.items() if k in fields}))
                chosen = {**chosen, **asdict(fresh)}
                self._select_model(chosen)
            else:
                self.selected = self.agent = self.agent_chat = None
            self.emit("advisor", saved)
            self.emit("models", {"models": self.models})
            self.emit("discovery", {"phase": "ready" if chosen else "empty", "message": "Saved model comparison",
                                    "detail": "Previous timings · Benchmark again for a fresh comparison", "selected": self.selected})
            return
        self._compare_models(found)

    def advise(self, preferences):
        self.advisor_cancel.clear()
        self.model_preferences = Preferences.parse(preferences)
        (self.folder / "advisor-preferences.json").write_text(json.dumps(asdict(self.model_preferences)), encoding="utf-8")
        found = self.available_models
        if not found:
            self.scan()
        else:
            self._compare_models(found)

    def _compare_models(self, found):
        if self.model_preferences is None:
            raise ValueError("Choose a model style first")
        self.advice = compare(found, self.model_preferences, self.emit, self.advisor_cancel.is_set)
        if not self.advisor_cancel.is_set():
            cache.write(self.folder, self.advice, found)
        self.models = self.advice["results"]
        self.emit("models", {"models": self.models})
        chosen = self.advice["selected"]
        if chosen and not self.advisor_cancel.is_set():
            self._select_model(chosen)
            self.emit("discovery", {"phase": "ready", "message": "Best tested model connected", "selected": self.selected,
                                    "detail": "Passed all 3 checks · " + str(round(chosen["benchmark"]["warm_latency_ms"] / 1000, 1)) + " s per warm test"})
        else:
            if not self.advisor_cancel.is_set():
                self.selected = self.agent = self.agent_chat = None
            self.emit("discovery", {"phase": "empty", "message": "No matching model passed every check",
                                    "detail": "Review the test results, change your model style, or add another vision/tool model on the serving PC"})

    def _select_model(self, chosen):
        self.selected = activate(chosen)
        self.agent = self.agent_chat = None
        chat = self.new_chat()["chat"]
        self.emit("model_selected", {"selected": self.selected, "chat_id": chat["id"]})

    def select_model(self, name, endpoint):
        report = self.advice or {}
        rows = report.get("results", [])
        row = next((r for r in rows if r["name"] == name and r["endpoint"] == endpoint), None)
        if not row or not row.get("verified") or row.get("check_error"):
            raise ValueError("Choose a tested vision/tool model from the current comparison")
        self._select_model(row)
        report["manual_selected"] = row
        (self.folder / "advisor-report.json").write_text(json.dumps(report), encoding="utf-8")
        self.emit("discovery", {"phase": "ready", "message": "Model selected for a new task", "selected": self.selected,
                                "detail": str(row["benchmark"]["passed"]) + "/3 checks passed · Manual selection"})

    def download_model(self, name, endpoint):
        from integrations.freefall.advisor.download import pull

        choices = self.advice.get("suggestions", []) if self.advice else []
        suggestion = next((row for row in choices if row["name"] == name and row["endpoint"] == endpoint), None)
        if suggestion is None:
            raise ValueError("Choose a model from the current advisor suggestions")
        answer = self.ask([{"qid": "download", "question": f"Download {name} (about {suggestion['download_gb']} GB) on {urlsplit(endpoint).netloc}? This uses that model PC's disk and network. Memory fit is estimated; it will be tested after download.",
                            "choices": ["Download on model PC", "Cancel"]}])
        if answer.get("answers", {}).get("download") != "Download on model PC":
            return
        self.advisor_cancel.clear()
        pull(suggestion, self.emit, self.advisor_cancel.is_set)
        if not self.advisor_cancel.is_set():
            self.scan()

    def new_chat(self):
        chat_id = uuid.uuid4().hex
        self.chats[chat_id] = {"id": chat_id, "title": "New task", "quality": self.quality, "messages": [], "history": [], "updated": time.time()}
        self.save()
        return {"chat": {k: v for k, v in self.chats[chat_id].items() if k != "history"}}

    def set_quality(self, quality):
        if quality not in {"careful", "fast"} or self.busy:
            raise ValueError("Choose Careful or Fast after the current task ends")
        self.quality = quality
        (self.folder / "settings.json").write_text(json.dumps({"quality": quality}), encoding="utf-8")
        return {"quality": quality}

    def ask(self, questions):
        request_id = uuid.uuid4().hex
        event = threading.Event()
        record = {"event": event, "answer": {"outcome": "cancelled"}}
        with self.lock:
            self.pending[request_id] = record
        self.emit("cursor", {"active": False, "immediate": True})
        self.emit("question", {"id": request_id, "questions": questions})
        event.wait(60)
        with self.lock:
            self.pending.pop(request_id, None)
        self.emit("question_closed", {"id": request_id})
        if self.acting and not self.stopped and record["answer"].get("outcome") == "submitted":
            self.emit("cursor", {"active": True})
        return record["answer"]

    def answer(self, request_id, answer):
        with self.lock:
            record = self.pending.get(request_id)
            if not record:
                raise ValueError("This confirmation has expired")
            record["answer"] = answer
            record["event"].set()
        return {"accepted": True}

    def _make_agent(self, chat_id, message_id):
        from run_agent import AIAgent

        factory = self.agent_factory or AIAgent
        model = self.selected
        if model is None:
            raise ValueError("Connect a local vision model before sending a task")
        skill = (Path(__file__).parents[1] / "SKILL.md").read_text(encoding="utf-8")
        careful = self.chats[chat_id].get("quality", "careful") == "careful"
        max_output = 4096 if careful else 2048
        if model.get("context_length"):
            max_output = min(max_output, max(512, model["context_length"] // 4))
        skill += "\n\nTask pacing: " + ("Take at most 3 predictable actions per batch and inspect each result." if careful else "Batch predictable actions; inspect after navigation.")
        return factory(model=model["name"], base_url=model["endpoint"], api_key="local",
                       provider="custom", enabled_toolsets=["freefall", "clarify"], quiet_mode=True,
                       skip_context_files=True, skip_memory=True, skip_background_review=True,
                       session_id=chat_id, max_iterations=60, max_tokens=max_output,
                       request_overrides={"temperature": 0.2, "parallel_tool_calls": False, **discovery.inference_options(model.get("server"))},
                       ephemeral_system_prompt=skill, clarify_callback=self.ask,
                       stream_delta_callback=self._stream_delta,
                       tool_start_callback=self.tool_start, tool_complete_callback=self.tool_complete)

    def _stream_delta(self, text):
        # Unverified completion claims never reach the chat, even briefly.
        if isinstance(text, str):
            self.output_chunks.append(text)

    def tool_start(self, call_id, name, args):
        if name.endswith(("desktop_act", "desktop_open_url")) and self.mode == "drive":
            self.acting = True
            self.emit("cursor", {"active": True})
        self.emit("activity", {"id": call_id, "name": name, "args": args, "status": "running"})

    def tool_complete(self, call_id, name, args, result):
        if name.endswith(("desktop_act", "desktop_open_url")):
            self.acting = False
            self.emit("cursor", {"active": False})
        if self.evidence and name.startswith("mcp__freefall__"):
            self.evidence.record(name, result)
            if self.evidence.frame.get("stopped"):
                self.stopped = True
                self.emit("cursor", {"active": False, "immediate": True})
                if self.agent:
                    self.agent.interrupt(hard_cancel=True)
        self.emit("activity", {"id": call_id, "name": name, "status": "done",
                              "receipt": self.evidence.summary("working", "") if self.evidence else None})
        image = tool_image(result)
        if image:
            self.emit("frame", {"url": image, "captured": time.time()})

    def _observe_task(self):
        assert self.evidence is not None
        result = self.call_desktop("desktop_observe")
        self.evidence.record("desktop_observe", result)
        if self.evidence.frame.get("stopped"):
            self.stopped = True
            raise ValueError("Desktop control was interrupted. Choose Resume to continue")
        if self.evidence.frame.get("desktop", {}).get("input_available") is False:
            raise ValueError("Windows is locked or its interactive session is unavailable. Unlock this PC before sending a desktop task.")
        if not self.evidence.frame or not self.evidence.image:
            raise ValueError("The desktop connection did not return a usable screenshot")
        self.emit("frame", {"url": self.evidence.image, "captured": time.time()})

    def _completion_check(self, candidate, careful):
        assert self.evidence is not None
        missing = self.evidence.missing(candidate)
        native_fallback = missing is not None and self.evidence.native_launch_matches_task()
        if (missing is not None and not native_fallback) or (not careful and not native_fallback) or not (action_requested(self.evidence.task) or claims_execution(candidate)):
            return missing, False
        self.emit("phase", {"title": "Checking the result on screen", "detail": "Comparing the captured result with your request"})
        try:
            check = screen_check(self.selected, self.evidence)
        except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
            check = {"status": "unverified", "evidence": str(exc)[:300], "next_step": ""}
        if check["status"] != "complete":
            return check["evidence"] + " " + check.get("next_step", ""), False
        return None, True

    def _run_checked(self, chat, text):
        agent = self.agent
        assert agent is not None
        self.evidence = Evidence(text, self.mode)
        careful = chat.get("quality", "careful") == "careful"
        if action_requested(text):
            self._observe_task()
            message = self.evidence.content(text)
        else:
            message = text
        missing, candidate = None, ""
        for attempt in range(3 if careful else 2):
            if self.stopped:
                break
            self.output_chunks = []
            self.emit("phase", {"title": "Planning from the current screen" if attempt == 0 else "Checking and correcting the task",
                                "detail": "Only confirmed desktop actions count as execution"})
            result = agent.run_conversation(message, conversation_history=chat["history"])
            chat["history"] = result.get("messages") or chat["history"]
            candidate = result.get("final_response") or "".join(self.output_chunks)
            missing, checked = self._completion_check(candidate, careful)
            if self.stopped:
                break
            if missing is None:
                final = self.evidence.confirmed_browser_text() or candidate or "No text reply was returned"
                self.emit("verification", self.evidence.summary("screen_checked" if checked else "receipts_checked",
                                                                 "Screen check passed" if checked else "Execution receipts checked"))
                return final
            if self.stopped or self.mode != "drive" or self.evidence.halted:
                break
            if attempt < (2 if careful else 1):
                self._observe_task()
                message = self.evidence.content(
                    "[Execution check] The preceding reply is unverified: " + missing +
                    "\nContinue the original task using real desktop tools and the current frame_id. "
                    "Do not repeat a claim of success or replay old actions. Inspect the screen and correct the next step. "
                    "If the tools do not work, explain the blocker honestly.\nOriginal task: " + text)
        detail = "Control was stopped" if self.stopped else missing or "No completion evidence was returned"
        self.emit("verification", self.evidence.summary("stopped" if self.stopped else "unverified", detail))
        return ("Stopped. " if self.stopped else "I could not verify this task. ") + detail + \
            "\n\nConfirmed desktop actions: " + str(self.evidence.executed) + \
            ". The model's unsupported completion claim was not accepted."

    def send(self, chat_id, text):
        from approval.context import reset_hermes_interactive_context, set_hermes_interactive_context
        from tools.mcp.elicitation import bound_form_asker

        if not self.selected:
            raise ValueError("Connect a local vision model before sending a task")
        if self.stopped:
            raise ValueError("Desktop control is stopped. Use Resume when you are ready")
        if chat_id not in self.chats:
            raise ValueError("Chat no longer exists")
        chat = self.chats[chat_id]
        chat["messages"].append({"id": uuid.uuid4().hex, "role": "user", "text": text})
        if chat["title"] == "New task":
            chat["title"] = text[:60]
        self.save()
        message_id = uuid.uuid4().hex
        self.emit("message", {"chat_id": chat_id, "id": message_id, "role": "assistant", "text": ""})
        token = set_hermes_interactive_context(True)
        try:
            with bound_form_asker(self.ask):
                navigation = parse_navigation(text) if self.mode == "drive" else None
                if navigation:
                    final = run_navigation(self, chat, text, navigation)
                else:
                    if self.agent is None or self.agent_chat != chat_id:
                        self.agent = self._make_agent(chat_id, message_id)
                        self.agent_chat = chat_id
                    else:
                        self.agent.stream_delta_callback = self._stream_delta
                    final = self._run_checked(chat, text)
            chat["messages"].append({"id": message_id, "role": "assistant", "text": final})
            chat["updated"] = time.time()
            self.save()
            self.emit("message", {"chat_id": chat_id, "id": message_id, "role": "assistant", "text": final, "final": True})
        finally:
            self.acting = False
            self.emit("cursor", {"active": False, "immediate": True})
            reset_hermes_interactive_context(token)

    @staticmethod
    def call_desktop(name, args=None):
        if name == "desktop_open_url":
            from tools.calls import handle_function_call

            # The registered handler carries the caller's form/approval context
            # into the MCP session; raw ClientSession calls lose that context.
            return handle_function_call("mcp__freefall__desktop_open_url", args or {}, enabled_toolsets=["freefall"])
        from tools.mcp.models import get_runtime_store
        from tools.mcp.runtime import _run_on_mcp_loop

        server = next((s for s in get_runtime_store().servers.values() if s.name == "freefall" and s.session), None)
        session = server.session if server is not None else None
        if session is None:
            raise ValueError("Desktop connection is not ready")
        return _run_on_mcp_loop(lambda: session.call_tool(name, args or {}), timeout=25)

    def capture(self):
        result = self.call_desktop("desktop_observe")
        if getattr(result, "is_error", False) or getattr(result, "isError", False):
            raise ValueError("Desktop capture was refused")
        for block in result.content:
            if getattr(block, "type", None) == "image":
                mime = getattr(block, "mime_type", None) or getattr(block, "mimeType", "image/jpeg")
                self.emit("frame", {"url": f"data:{mime};base64,{block.data}", "captured": time.time()})
                return
        raise ValueError("No screenshot was returned")

    def stop(self):
        self.stopped = True
        self.advisor_cancel.set()
        self.emit("cursor", {"active": False, "immediate": True})
        if self.agent:
            self.agent.interrupt(hard_cancel=True)
        with self.lock:
            for record in self.pending.values():
                record["event"].set()
        try:
            self.call_desktop("desktop_stop")
        except (ValueError, TimeoutError):
            pass  # Interrupt still stops the planner when the desktop process is absent.
        self.emit("state", self.state())
        return {"stopped": True}

    def resume(self):
        from tools.mcp.manager import discover_mcp_tools
        from tools.mcp.runtime import shutdown_mcp_servers

        shutdown_mcp_servers()
        discover_mcp_tools(allowed_mcp_names=["freefall"])
        self.stopped = False

    def set_mode(self, mode):
        if mode not in {"drive", "dry-run"}:
            raise ValueError("Unsupported control mode")
        config = ConfigStore.active()
        from hermes_cli.config_store import ConfigLayer

        entry = config.read(ConfigLayer.RAW)["mcp_servers"]["freefall"]
        args = entry["args"]
        args[args.index("--mode") + 1] = mode
        config.set_key("mcp_servers.freefall", entry)
        self.mode = mode
        self.resume()

    def close(self):
        self.stop()
        self.pool.shutdown(wait=False, cancel_futures=True)
