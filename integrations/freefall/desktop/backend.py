"""Line-delimited, local-stdio protocol owned by the native Electron app."""

from __future__ import annotations

import hermes_bootstrap  # activate the shipped Hermes dependency contract first

import json
import logging
import os
import sys
import threading
from pathlib import Path

from hermes_cli.config_store import ConfigStore
from integrations.freefall.configure import configure
from integrations.freefall.desktop.runtime import Runtime


def main():
    wire = sys.stdout
    sys.stdout = sys.stderr
    lock = threading.Lock()

    def emit(event, data):
        with lock:
            wire.write(json.dumps({"event": event, "data": data}, ensure_ascii=True) + "\n")
            wire.flush()

    runtime = Runtime(emit)
    descriptor = json.loads(Path(os.environ["OXYTOCIN_RUNTIME_FILE"]).read_text(encoding="utf-8"))
    root = Path(os.environ["OXYTOCIN_APP_ROOT"])
    python = (root / descriptor["freefall_python"]).resolve()
    configure(python, mode="drive")
    runtime.mode = "drive"
    if descriptor.get("freefall_dependencies"):
        from hermes_cli.config_store import ConfigLayer
        config = ConfigStore.active()
        entry = config.read(ConfigLayer.RAW)["mcp_servers"]["freefall"]
        source = (root / descriptor["freefall_source"]).resolve()
        entry["cwd"] = str(source)
        entry["env"] = {"PYTHONPATH": os.pathsep.join([str(source / "src"), str((root / descriptor["freefall_dependencies"]).resolve())]),
                        **{key: os.environ[key] for key in ("OXYTOCIN_CURSOR_HWND", "OXYTOCIN_CURSOR_PID") if key in os.environ}}
        entry["args"] = [str((root / descriptor["freefall_boot"]).resolve()), "desktop", "--mode", "drive"]
        config.set_key("mcp_servers.freefall", entry)

    def dispatch(method, params):
        if method == "state":
            return runtime.state()
        if method == "new_chat":
            return runtime.new_chat()
        if method == "quality":
            return runtime.set_quality(params.get("quality"))
        if method == "scan":
            return runtime.start_job(runtime.scan, params.get("networks"))
        if method == "advise":
            return runtime.start_job(runtime.advise, params.get("preferences") or {})
        if method == "download_model":
            return runtime.start_job(runtime.download_model, str(params.get("name", "")), str(params.get("endpoint", "")))
        if method == "select_model":
            return runtime.start_job(runtime.select_model, str(params.get("name", "")), str(params.get("endpoint", "")))
        if method == "send":
            text = str(params.get("text", "")).strip()
            if not text or len(text) > 32000:
                raise ValueError("Enter a task of at most 32000 characters")
            return runtime.start_job(runtime.send, str(params.get("chat_id", "")), text)
        if method == "answer":
            return runtime.answer(str(params["id"]), params["answer"])
        if method == "stop":
            return runtime.stop()
        jobs = {"capture": runtime.capture, "resume": runtime.resume}
        if method in jobs:
            return runtime.start_job(jobs[method])
        if method == "mode":
            return runtime.start_job(runtime.set_mode, params.get("mode"))
        raise ValueError("Unknown app request")

    emit("ready", runtime.state())
    try:
        for line in sys.stdin:
            request = {}
            try:
                if len(line) > 65536:
                    raise ValueError("Request exceeded 64 KiB")
                request = json.loads(line)
                result = dispatch(request["method"], request.get("params") or {})
                emit("response", {"id": request["id"], "result": result})
            except Exception as exc:
                logging.getLogger(__name__).exception("App request failed")
                emit("response", {"id": request.get("id"), "error": str(exc)[:1500]})
    finally:
        runtime.close()


if __name__ == "__main__":
    main()
