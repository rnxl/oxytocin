"""LAN Ollama needs its active context and tool-compatible thinking settings."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from hermes_cli.config_store import ConfigLayer, ConfigStore
from integrations.freefall import discovery


def test_ollama_active_context_and_request_options_roundtrip():
    calls = []
    context = [8192]
    profiles = {}
    active = ["gemma-12B"]

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            return

        def reply(self, data, status=200):
            body = json.dumps(data).encode()
            self.send_response(status)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            models = [{"name": active[0], "context_length": context[0]}] if self.path == "/api/ps" else [
                {"name": "gemma-12B", "details": {"parameter_size": "12B"}, "size": 1000, "digest": "sha256:" + "a" * 64},
                {"name": "unavailable-14B"}]
            if self.path == "/api/tags":
                models += [{"name": name, "size": 1000, "digest": "sha256:" + "a" * 64} for name in profiles]
            self.reply({"models": models})

        def do_POST(self):
            data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if self.path == "/api/create":
                profiles[data["model"]] = data["parameters"]["num_ctx"]
                return self.reply({"status": "success"})
            if self.path == "/api/show":
                if data["model"] == "unavailable-14B":
                    return self.reply({}, 503)
                return self.reply({"capabilities": ["vision", "tools"], "parameters": "num_ctx " + str(profiles.get(data["model"], 8192))})
            calls.append(data)
            active[0] = data["model"]
            context[0] = profiles.get(data["model"], 8192)
            self.reply({"choices": [{"message": {"tool_calls": [{"function": {
                "name": "report_colors", "arguments": '{"left":"red","right":"blue"}'}}]}}]})

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        models = discovery.inspect_server("127.0.0.1", server.server_port)
        model = models[0]
        assert models[1].server == "ollama" and models[1].vision is None
        assert model.server == "ollama" and model.loaded and model.context_length == 8192
        verified = discovery.verify(model)
        discovery.configure_model(verified)
        assert calls[0]["reasoning_effort"] == "none"
        assert calls[0]["tool_choice"] == "auto"
        assert verified.name.startswith("oxytocin/gemma-12b-")
        assert verified.source_model == "gemma-12B"
        assert len(profiles) == 1
        assert len(calls) == 2
        config = ConfigStore.active().read(ConfigLayer.RAW)["model"]
        assert config["context_length"] == 64000
        assert config["ollama_num_ctx"] == 64000
        assert config["extra_body"] == {"reasoning_effort": "none"}
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
