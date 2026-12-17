"""Chat, discovery and human input for the native app. No alternate agent loop."""

from __future__ import annotations

import base64
import json
import logging
import re
import socket
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path

from hermes_cli.config_store import ConfigStore
from hermes_constants import get_hermes_home
from integrations.freefall import discovery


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
        self.mode = "dry-run"
        self.pending = {}
        self.lock = threading.RLock()
        self.folder = get_hermes_home() / "freefall-desktop"
        self.folder.mkdir(parents=True, exist_ok=True)
        self.chats = self._load()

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
                "mode": self.mode, "selected": self.selected, "models": self.models, "chats": self.public_chats()}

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

        self.emit("discovery", {"phase": "searching", "message": "Looking for model servers on your network"})
        discover_mcp_tools(allowed_mcp_names=["freefall"])
        subnets = discovery.connected_networks() if not networks else networks
        found = discovery.discover(subnets)
        self.models = [asdict(model) for model in found]
        self.emit("models", {"models": self.models, "networks": subnets})
        failures = []
        for model in found:
            if model.vision is False or model.tools is False:
                continue
            self.emit("discovery", {"phase": "verifying", "message": f"Checking {model.name}", "model": model.name})
            try:
                verified = discovery.verify(model)
            except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
                failures.append({"name": model.name, "reason": str(exc)[:300]})
                continue
            discovery.configure_model(verified)
            self.selected = asdict(verified)
            self.agent = None
            self.emit("discovery", {"phase": "ready", "message": "Local model connected", "selected": self.selected})
            return
        self.selected = None
        self.emit("discovery", {"phase": "empty", "message": "No suitable model server found", "failures": failures,
                                "detail": "On the model PC, enable LAN serving in Ollama or LM Studio and allow its API port. Then scan again."})

    def new_chat(self):
        chat_id = uuid.uuid4().hex
        self.chats[chat_id] = {"id": chat_id, "title": "New task", "messages": [], "history": [], "updated": time.time()}
        self.save()
        return {"chat": {k: v for k, v in self.chats[chat_id].items() if k != "history"}}

    def ask(self, questions):
        request_id = uuid.uuid4().hex
        event = threading.Event()
        record = {"event": event, "answer": {"outcome": "cancelled"}}
        with self.lock:
            self.pending[request_id] = record
        self.emit("question", {"id": request_id, "questions": questions})
        event.wait(60)
        with self.lock:
            self.pending.pop(request_id, None)
        self.emit("question_closed", {"id": request_id})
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
        return factory(model=model["name"], base_url=model["endpoint"], api_key="local",
                       provider="custom", enabled_toolsets=["freefall", "clarify"], quiet_mode=True,
                       skip_context_files=True, skip_memory=True, skip_background_review=True,
                       session_id=chat_id, max_iterations=80, ephemeral_system_prompt=skill, clarify_callback=self.ask,
                       stream_delta_callback=lambda text: self.emit("delta", {"chat_id": chat_id, "id": message_id, "text": text}),
                       tool_start_callback=self.tool_start, tool_complete_callback=self.tool_complete)

    def tool_start(self, call_id, name, args):
        self.emit("activity", {"id": call_id, "name": name, "args": args, "status": "running"})

    def tool_complete(self, call_id, name, args, result):
        self.emit("activity", {"id": call_id, "name": name, "status": "done"})
        text = json.dumps(result) if isinstance(result, dict) else str(result)
        # Hermes' renderer has already cached the screenshot. Reuse it: another
        # observe call here would consume the frame ID the model just received.
        for path in re.findall(r"MEDIA:([^\n]+?\.(?:png|jpe?g|webp))", text):
            candidate = Path(path.strip().replace("\\\\", "\\"))
            if candidate.is_file() and candidate.stat().st_size <= 16 * 1024 * 1024:
                mime = "image/png" if candidate.suffix == ".png" else "image/jpeg"
                self.emit("frame", {"url": f"data:{mime};base64," + base64.b64encode(candidate.read_bytes()).decode(),
                                    "captured": time.time()})
                break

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
                if self.agent is None or self.agent_chat != chat_id:
                    self.agent = self._make_agent(chat_id, message_id)
                    self.agent_chat = chat_id
                else:
                    self.agent.stream_delta_callback = lambda chunk: self.emit("delta", {"chat_id": chat_id, "id": message_id, "text": chunk})
                result = self.agent.run_conversation(text, conversation_history=chat["history"])
            final = result.get("final_response") or ("Stopped" if self.stopped else "Task ended without a text reply")
            chat["history"] = result.get("messages") or chat["history"]
            chat["messages"].append({"id": message_id, "role": "assistant", "text": final})
            chat["updated"] = time.time()
            self.save()
            self.emit("message", {"chat_id": chat_id, "id": message_id, "role": "assistant", "text": final, "final": True})
        finally:
            reset_hermes_interactive_context(token)

    @staticmethod
    def call_desktop(name):
        from tools.mcp.models import get_runtime_store
        from tools.mcp.runtime import _run_on_mcp_loop

        server = next((s for s in get_runtime_store().servers.values() if s.name == "freefall" and s.session), None)
        session = server.session if server is not None else None
        if session is None:
            raise ValueError("Desktop connection is not ready")
        return _run_on_mcp_loop(lambda: session.call_tool(name, {}), timeout=15)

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
