"""Local model discovery and vision/tool qualification over real loopback HTTP."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from hermes_cli.config_store import ConfigLayer, ConfigStore
from hermes_constants import get_hermes_home
from integrations.freefall import discovery
from tools.vision_tools import _native_tool_result_images


@pytest.fixture
def model_server():
    calls = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            return

        def reply(self, payload, status=200):
            body = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path != "/api/v1/models":
                self.reply({}, 404)
                return
            self.reply({"models": [
                {"type": "embedding", "key": "embedding-900B"},
                {"type": "llm", "key": "text-405B", "params_string": "405B", "capabilities": {"vision": False, "trained_for_tool_use": True}},
                {"type": "llm", "key": "vision-32B", "params_string": "32B", "capabilities": {"vision": True, "trained_for_tool_use": True}},
                {"type": "llm", "key": "vision-72B", "params_string": "72B", "capabilities": {"vision": True, "trained_for_tool_use": True},
                 "loaded_instances": [{"config": {"context_length": 32768}}]},
            ]})

        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            calls.append(payload)
            self.reply({"choices": [{"message": {"tool_calls": [{"function": {
                "name": "report_colors", "arguments": json.dumps({"left": "red", "right": "blue"})}}]}}]})

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server.server_port, calls
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_discovery_selects_largest_verified_vision_tool_model(model_server, monkeypatch):
    port, calls = model_server
    monkeypatch.setattr(discovery, "connected_networks", list)
    monkeypatch.setattr("sys.argv", ["discovery", "--ports", str(port), "--configure"])
    discovery.main()
    report = json.loads((get_hermes_home() / "freefall-models.json").read_text())
    assert report["selected"]["name"] == "vision-72B"
    assert report["selected"]["verified"]
    assert len(calls) == 1
    assert calls[0]["tool_choice"] == "auto"
    assert calls[0]["messages"][0]["content"][1]["image_url"]["url"].startswith("data:image/png;base64,")
    config = ConfigStore.active().read(ConfigLayer.RAW)
    assert config["model"]["default"] == "vision-72B"
    assert config["model"]["base_url"] == f"http://127.0.0.1:{port}/v1"
    assert config["agent"]["image_input_mode"] == "native"
    assert _native_tool_result_images("custom", "vision-72B", config), "Verified custom models must receive MCP screenshots"


def test_network_scope_and_size_bounds():
    assert discovery.ipconfig_networks("IPv4 192.168.40.67\nMask 255.255.255.0\nGateway 192.168.40.1") == ["192.168.40.0/24"]
    assert discovery.parameter_count("Qwen3-VL-235B-A22B") == 235
    assert discovery.parameter_count("900M") == 0.9
    with pytest.raises(ValueError, match="RFC1918"):
        discovery.hosts_for(["8.8.8.0/24"])
    with pytest.raises(ValueError, match="too large"):
        discovery.hosts_for(["10.0.0.0/8"])


def test_incorrect_image_tool_result_is_rejected(model_server, monkeypatch):
    port, _ = model_server
    original = discovery.request

    def wrong(url, data=None, **kwargs):
        response = original(url, data, **kwargs)
        response["choices"][0]["message"]["tool_calls"][0]["function"]["arguments"] = '{"left":"blue","right":"red"}'
        return response

    monkeypatch.setattr(discovery, "request", wrong)
    with pytest.raises(ValueError, match="correct image colors"):
        discovery.verify(discovery.Model(f"http://127.0.0.1:{port}/v1", "vision-72B", "test"))


def test_text_that_describes_a_tool_call_is_rejected(model_server, monkeypatch):
    port, _ = model_server
    original = discovery.request

    def text_only(url, data=None, **kwargs):
        response = original(url, data, **kwargs)
        response["choices"][0]["message"] = {"content": 'report_colors(left="red", right="blue")'}
        return response

    monkeypatch.setattr(discovery, "request", text_only)
    with pytest.raises(ValueError, match="native tool parser"):
        discovery.verify(discovery.Model(f"http://127.0.0.1:{port}/v1", "vision-72B", "test"))
