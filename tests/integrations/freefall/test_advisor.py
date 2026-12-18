"""Model selection measures vision/actions and speed, preserves variant choice, and never auto-downloads."""
import json
import threading
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from integrations.freefall.advisor import service
from integrations.freefall.advisor import cache
from integrations.freefall.advisor.hardware import server_hardware
from integrations.freefall.advisor.preferences import Preferences, candidates, variant
from integrations.freefall.desktop.runtime import Runtime
from integrations.freefall.discovery import Model


def test_variant_requires_a_choice_and_unknown_is_not_assumed_standard():
    with pytest.raises(ValueError, match="Choose"):
        Preferences.parse({})
    models = [Model("http://127.0.0.1:1/v1", name, "fixture") for name in
              ("qwen3.5:9b", "huihui_ai/gemma-4-abliterated:12b", "custom-unknown")]
    assert variant(models[2].name) == "unknown"
    assert [m.name for m in candidates(models, Preferences("standard"))] == ["qwen3.5:9b"]
    assert [m.name for m in candidates(models, Preferences("abliterated"))] == [models[1].name]
    assert len(candidates(models, Preferences("either"))) == 3


def test_working_smaller_model_beats_large_slow_or_inaccurate_model():
    def row(name, parameters, latency, passed):
        return {"name":name, "parameters_b":parameters, "benchmark":{"passed":passed, "eligible":passed == 3, "warm_latency_ms":latency}}
    fast = row("fast-9b", 9, 2000, 3)
    large = row("large-35b", 35, 18000, 3)
    inaccurate = row("wrong-72b", 72, 1000, 2)
    assert service.winner([large, inaccurate, fast], "balanced") is fast
    assert service.winner([large, inaccurate, fast], "speed") is fast
    assert service.winner([large, inaccurate, fast], "quality") is large
    assert service.winner([inaccurate], "balanced") is None


def test_saved_comparison_invalidates_when_weights_or_preferences_change(tmp_path):
    models = [Model("http://127.0.0.1:1/v1", "qwen3.5:9b", "ollama", weight_digest="first")]
    report = {"preferences":{"variant":"standard", "priority":"balanced"}, "results":[]}
    cache.write(tmp_path, report, models)
    assert cache.read(tmp_path, Preferences("standard"), models)["cached"]
    assert cache.read(tmp_path, Preferences("abliterated"), models) is None
    assert cache.read(tmp_path, Preferences("standard"), [replace(models[0], weight_digest="changed")]) is None


@pytest.fixture
def model_api():
    calls = []
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            return

        def do_POST(self):
            data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            calls.append((self.path, data))
            if self.path == "/api/pull":
                body = b'{"status":"pulling","total":100,"completed":50}\n{"status":"success"}\n'
            else:
                function = data["tools"][0]["function"]["name"]
                if function == "report_colors":
                    args = {"left":"red", "right":"blue"}
                elif "Save button" in data["messages"][0]["content"][0]["text"]:
                    args = {"action":"click", "x":620, "y":392, "text":"", "complete":False}
                    if "bad" in data["model"]:
                        args["x"] = 10
                else:
                    args = {"action":"press", "x":0, "y":0, "text":"ctrl+l", "complete":False}
                body = json.dumps({"choices":[{"message":{"tool_calls":[{"function":{"name":function, "arguments":json.dumps(args)}}]}}],
                                   "usage":{"completion_tokens":30}}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/v1", calls
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_real_http_benchmarks_reject_wrong_click_and_send_only_synthetic_images(model_api, monkeypatch):
    endpoint, calls = model_api
    monkeypatch.setattr(service, "local_hardware", lambda: {"source":"this_pc", "ram_gib":32, "gpus":[]})
    models = [Model(endpoint, name, "fixture", size) for name, size in (("good-9b", 9), ("bad-72b", 72))]
    report = service.compare(models, Preferences("either"), lambda *_: None, lambda: False)
    assert report["selected"]["name"] == "good-9b"
    assert report["results"][1]["benchmark"]["passed"] == 2
    assert len(calls) == 6 and all(path == "/v1/chat/completions" for path, _ in calls)
    for _, payload in calls:
        assert payload["messages"][0]["content"][1]["image_url"]["url"].startswith("data:image/png;base64,")
        assert payload["tools"][0]["function"]["name"] in {"report_action", "report_colors"}
    runtime = Runtime(lambda *_: None)
    runtime.advice = report
    runtime.select_model("bad-72b", endpoint)
    assert runtime.selected["name"] == "bad-72b" and not runtime.selected["benchmark"]["eligible"]
    with pytest.raises(ValueError, match="tested vision"):
        runtime.select_model("unseen-model", endpoint)
    runtime.pool.shutdown(wait=True)


def test_runtime_waits_for_variant_then_saves_it_without_changing_old_history(model_api, monkeypatch):
    endpoint, calls = model_api
    events = []
    runtime = Runtime(lambda event, data: events.append((event, data)))
    models = [Model(endpoint, "qwen3.5:9b", "fixture", 9)]
    monkeypatch.setattr("tools.mcp.manager.discover_mcp_tools", lambda **_: None)
    monkeypatch.setattr("integrations.freefall.discovery.discover", lambda *_: models)
    monkeypatch.setattr(service, "local_hardware", lambda: {"ram_gib":32, "gpus":[]})
    old = runtime.new_chat()["chat"]["id"]
    runtime.chats[old]["history"] = [{"role":"user", "content":"Keep this conversation"}]
    runtime.scan(["127.0.0.0/24"])
    assert not calls and runtime.selected is None
    assert any(event == "discovery" and data["phase"] == "preference_required" for event, data in events)
    runtime.stopped = True
    runtime.advise({"variant":"standard", "priority":"balanced"})
    assert runtime.selected["name"] == "qwen3.5:9b" and runtime.stopped
    assert runtime.chats[old]["history"] == [{"role":"user", "content":"Keep this conversation"}]
    assert len(runtime.chats) == 2
    runtime.set_quality("fast")
    restored = Runtime(lambda *_: None)
    assert restored.model_preferences == Preferences("standard")
    runtime.advise({"variant":"abliterated"})
    assert runtime.selected is None
    runtime.pool.shutdown(wait=True)
    restored.pool.shutdown(wait=True)


def test_remote_hardware_never_uses_the_clients_memory():
    model = Model("http://192.168.1.2:11434/v1", "fixture", "ollama")
    data = {"models":[{"name":"fixture", "size":10 * 2**30, "size_vram":5 * 2**30}]}
    report = server_hardware(model, lambda *_args, **_kwargs: data, {"ram_gib":128, "gpus":[{"vram_gib":80}]})
    assert report["ram_gib"] is None and report["gpus"] == []
    assert report["placement"]["gpu_fraction"] == 0.5


def test_download_is_explicit_whitelisted_and_streamed(model_api, monkeypatch):
    endpoint, calls = model_api
    events = []
    runtime = Runtime(lambda event, data: events.append((event, data)))
    suggestion = {"name":"qwen3.5:9b", "endpoint":endpoint, "download_gb":6.6}
    runtime.advice = {"suggestions":[suggestion]}
    monkeypatch.setattr(runtime, "ask", lambda _: {"answers":{"download":"Cancel"}})
    runtime.download_model(suggestion["name"], endpoint)
    assert not calls
    with pytest.raises(ValueError, match="current advisor"):
        runtime.download_model("arbitrary-model", endpoint)
    monkeypatch.setattr(runtime, "ask", lambda _: {"answers":{"download":"Download on model PC"}})
    rescanned = []
    monkeypatch.setattr(runtime, "scan", lambda: rescanned.append(True))
    runtime.download_model(suggestion["name"], endpoint)
    assert calls[0] == ("/api/pull", {"model":"qwen3.5:9b", "stream":True})
    assert any("50%" in data["detail"] for _, data in events)
    assert rescanned == [True]
    runtime.pool.shutdown(wait=True)
