"""Discover local-network vision/tool models without cloud fallback or downloads."""

from __future__ import annotations

import argparse
import base64
import concurrent.futures
import ipaddress
import itertools
import json
import os
import re
import socket
import struct
import subprocess
import time
import urllib.request
import zlib
from dataclasses import asdict, dataclass, replace

from hermes_platform.resolver import system_tool
from integrations.freefall.ollama_profile import context_profile

PRIVATE = tuple(ipaddress.IPv4Network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))
PORTS = (11434, 1234, 8000, 8080, 5000)


@dataclass(frozen=True)
class Model:
    endpoint: str
    name: str
    server: str
    parameters_b: float = 0
    size_bytes: int = 0
    vision: bool | None = None
    tools: bool | None = None
    loaded: bool = False
    context_length: int = 0
    verified: bool = False
    probe_ms: float = 0
    max_context_length: int = 0
    source_model: str = ""
    weight_digest: str = ""


def private_address(address: str) -> bool:
    ip = ipaddress.ip_address(address)
    return ip.version == 4 and (ip.is_loopback or any(ip in network for network in PRIVATE))


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def request(url: str, data: dict | None = None, *, timeout: float = 2) -> dict:
    # Never send discovery, model identifiers or synthetic images through a system proxy.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    req = urllib.request.Request(url, data=json.dumps(data).encode() if data is not None else None,
                                 headers={"Content-Type": "application/json", "User-Agent": "hermes-freefall-local"})
    with opener.open(req, timeout=timeout) as response:
        body = response.read(2 * 1024 * 1024 + 1)
    if len(body) > 2 * 1024 * 1024:
        raise ValueError("Model server response exceeded 2 MiB")
    value = json.loads(body)
    if not isinstance(value, dict):
        raise ValueError("Model server returned a non-object response")
    return value


def ipconfig_networks(output: str) -> list[str]:
    addresses = re.findall(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])", output)
    networks = []
    for address, mask in itertools.pairwise(addresses):
        try:
            if not private_address(address) or ipaddress.ip_address(address).is_loopback:
                continue
            network = ipaddress.IPv4Network(f"{address}/{mask}", strict=False)
            # Large enterprise/VPN adapters scan the local /24 only by default.
            if network.prefixlen < 24:
                network = ipaddress.IPv4Network(f"{address}/24", strict=False)
            if any(network.subnet_of(n) for n in PRIVATE):
                networks.append(str(network))
        except ValueError:
            continue
    return sorted(set(networks))


def connected_networks() -> list[str]:
    if os.name == "nt":
        result = subprocess.run([system_tool("ipconfig")], capture_output=True, text=True, timeout=10, check=False,
                                creationflags=subprocess.CREATE_NO_WINDOW)
        networks = ipconfig_networks(result.stdout)
        if networks:
            return networks
    addresses = {str(row[4][0]) for row in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)}
    return sorted({str(ipaddress.IPv4Network(f"{a}/24", strict=False)) for a in addresses
                   if private_address(a) and not ipaddress.ip_address(a).is_loopback})


def hosts_for(networks: list[str], max_hosts: int = 512) -> list[str]:
    hosts = {"127.0.0.1"}
    for cidr in networks:
        network = ipaddress.IPv4Network(cidr, strict=False)
        if not any(network.subnet_of(n) for n in PRIVATE):
            raise ValueError(f"Discovery requires an RFC1918 IPv4 subnet: {cidr}")
        if network.num_addresses > max_hosts + 2:
            raise ValueError(f"{cidr} is too large; specify a /24 or raise --max-hosts deliberately")
        hosts.update(str(address) for address in network.hosts())
        if len(hosts) > max_hosts:
            raise ValueError("Discovery host limit exceeded; narrow --network")
    return sorted(hosts, key=ipaddress.ip_address)


def parameter_count(value) -> float:
    match = re.search(r"(\d+(?:\.\d+)?)\s*([BM])(?:\b|[-_])", str(value or ""), re.IGNORECASE)
    return float(match[1]) / (1000 if match[2].upper() == "M" else 1) if match else 0


def _ollama(root: str, data: dict) -> list[Model]:
    models = []
    running = _ollama_running(root)
    for row in data.get("models", [])[:128]:
        name = row.get("name") or row.get("model")
        if not isinstance(name, str) or not name or row.get("remote_host"):
            continue
        try:
            info = request(root + "/api/show", {"model": name}, timeout=10)
        except (OSError, ValueError, TypeError):
            # One unavailable metadata response must not lose the server's identity.
            info = {}
        # Ollama cloud models can be listed locally. Only accept locally stored weights.
        if info.get("remote_host") or info.get("remote_model"):
            continue
        caps = info.get("capabilities")
        details = row.get("details") or {}
        context = re.search(r"\bnum_ctx\s+(\d+)", str(info.get("parameters", "")))
        models.append(Model(root + "/v1", name, "ollama", parameter_count(details.get("parameter_size")),
                            int(row.get("size") or 0), "vision" in caps if isinstance(caps, list) else None,
                            "tools" in caps if isinstance(caps, list) else None,
                            loaded=name in running,
                            context_length=int(running.get(name, {}).get("context_length") or (context[1] if context else 0)),
                            max_context_length=max((value for key, value in (info.get("model_info") or {}).items()
                                                    if key.endswith(".context_length") and isinstance(value, int)), default=0),
                            weight_digest=str(row.get("digest") or "")))
    return models


def _ollama_running(root):
    try:
        rows = request(root + "/api/ps").get("models", [])
        return {row.get("name") or row.get("model"): row for row in rows if isinstance(row, dict)}
    except (OSError, ValueError, TypeError):
        return {}


def inference_options(server):
    # Ollama's OpenAI endpoint uses reasoning_effort, not the native think flag.
    # Long hidden thinking can consume the entire tool-call budget on small models.
    return {"reasoning_effort": "none"} if server == "ollama" else {}


def _lmstudio(root: str, data: dict) -> list[Model]:
    models = []
    for row in data.get("models", [])[:128]:
        if row.get("type") != "llm" or not row.get("key"):
            continue
        caps = row.get("capabilities") or {}
        instances = row.get("loaded_instances") or []
        context = (instances[0].get("config") or {}).get("context_length", 0) if instances else 0
        models.append(Model(root + "/v1", row["key"], "lmstudio", parameter_count(row.get("params_string")),
                            int(row.get("size_bytes") or 0), caps.get("vision"), caps.get("trained_for_tool_use"),
                            bool(instances), int(context or 0)))
    return models


def inspect_server(host: str, port: int) -> list[Model]:
    root = f"http://{host}:{port}"
    try:
        with socket.create_connection((host, port), timeout=0.3):
            pass
    except OSError:
        return []
    for route, parser in (("/api/tags", _ollama), ("/api/v1/models", _lmstudio)):
        try:
            data = request(root + route, timeout=10)
            if isinstance(data.get("models"), list):
                return parser(root, data)
        except (OSError, ValueError, TypeError, KeyError):
            continue
    try:
        data = request(root + "/v1/models")
        return [Model(root + "/v1", row["id"], "openai-compatible", parameter_count(row["id"]), loaded=True)
                for row in data.get("data", [])[:128] if isinstance(row, dict) and isinstance(row.get("id"), str)]
    except (OSError, ValueError, TypeError, KeyError):
        return []


def discover(networks: list[str], ports=PORTS, max_hosts=512) -> list[Model]:
    hosts = hosts_for(networks, max_hosts)
    jobs = [(host, port) for host in hosts for port in ports]
    models = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=64) as pool:
        for result in pool.map(lambda pair: inspect_server(*pair), jobs):
            models.extend(result)
    unique = {(m.endpoint, m.name): m for m in models}
    return sorted(unique.values(), key=lambda m: (m.parameters_b, m.size_bytes, m.loaded), reverse=True)


def _test_image() -> str:
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    rows = b"".join(b"\0" + bytes((255, 0, 0)) * 64 + bytes((0, 0, 255)) * 64 for _ in range(64))
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 128, 64, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")
    return "data:image/png;base64," + base64.b64encode(png).decode("ascii")


def verify(model: Model, timeout=120, *, allow_profile=True) -> Model:
    """Only synthetic pixels leave this process; never a desktop screenshot."""
    started = time.perf_counter()
    if model.server == "ollama" and 0 < model.max_context_length < 64000:
        raise ValueError("This model advertises less than the 64K context required by Hermes. Choose a vision/tool model with at least 64K context.")
    payload = {"model": model.name, "stream": False, "max_tokens": 2048, "temperature": 0,
               "messages": [{"role": "user", "content": [
                   {"type": "text", "text": "Inspect the two solid color panels. Call report_colors with the left and right panel colors as lowercase English color names."},
                   {"type": "image_url", "image_url": {"url": _test_image()}}]}],
               "tools": [{"type": "function", "function": {"name": "report_colors", "description": "Report image colors",
                   "parameters": {"type": "object", "properties": {"left": {"type": "string"}, "right": {"type": "string"}},
                                  "required": ["left", "right"], "additionalProperties": False}}}],
               "tool_choice": "auto"}
    payload.update(inference_options(model.server))
    data = request(model.endpoint + "/chat/completions", payload, timeout=timeout)
    calls = data["choices"][0]["message"].get("tool_calls") or []
    if not calls:
        raise ValueError("No structured tool call returned. Enable the server's native tool parser and the model's matching chat template; text that describes an action cannot execute it.")
    for call in calls:
        function = call.get("function") or {}
        if function.get("name") == "report_colors":
            args = json.loads(function["arguments"])
            if args.get("left", "").lower().strip() == "red" and args.get("right", "").lower().strip() == "blue":
                runtime = _ollama_running(model.endpoint.removesuffix("/v1")) if model.server == "ollama" else {}
                context = int(runtime.get(model.name, {}).get("context_length") or model.context_length)
                if model.server == "ollama" and context < 64000:
                    if allow_profile:
                        return verify(context_profile(model, request), timeout, allow_profile=False)
                    raise ValueError("Ollama did not load the profile's required 64K context. Configure the server context and reload the model.")
                return replace(model, vision=True, tools=True, verified=True, context_length=context,
                               probe_ms=round((time.perf_counter() - started) * 1000, 2))
    raise ValueError("Model did not return the correct image colors through a tool call")


def configure_model(model: Model):
    from hermes_cli.config_store import ConfigStore

    if not (model.verified and model.vision and model.tools):
        raise ValueError("Verify image and tool support before selecting a model")
    config = {"provider": "custom", "default": model.name, "base_url": model.endpoint, "api_key": "", "supports_vision": True}
    if options := inference_options(model.server):
        config["extra_body"] = options
        config["ollama_num_ctx"] = model.context_length
    if model.context_length:
        config["context_length"] = model.context_length
    ConfigStore.active().set_key("model", config)
    ConfigStore.active().set_key("agent.image_input_mode", "native")


def main():
    from hermes_constants import get_hermes_home

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--network", action="append", help="RFC1918 IPv4 CIDR; default connected local subnets")
    parser.add_argument("--ports", default=",".join(map(str, PORTS)))
    parser.add_argument("--max-hosts", type=int, default=512)
    parser.add_argument("--configure", action="store_true", help="Verify and select the largest working vision/tool model")
    args = parser.parse_args()
    ports = tuple(int(p) for p in args.ports.split(","))
    if not ports or len(ports) > 16 or any(not 1 <= p <= 65535 for p in ports) or not 1 <= args.max_hosts <= 4096:
        parser.error("Use 1–16 ports in 1..65535 and max-hosts in 1..4096")
    networks = args.network if args.network is not None else connected_networks()
    print(f"Discovering local models on {', '.join(networks) or 'localhost'}; ports {ports}", flush=True)
    models = discover(networks, ports, args.max_hosts)
    report = {"networks": networks, "ports": ports, "models": [asdict(m) for m in models], "selected": None, "failures": []}
    if args.configure:
        for model in models:
            if model.vision is False or model.tools is False:
                continue
            label = "".join(c for c in model.name if c.isprintable())
            print(f"Checking vision + tool use: {label} ({model.parameters_b:g}B) at {model.endpoint}", flush=True)
            try:
                selected = verify(model)
            except (OSError, ValueError, TypeError, KeyError, IndexError) as exc:
                report["failures"].append({"endpoint": model.endpoint, "name": model.name, "error": str(exc)[:300]})
                print(f"  Check failed: {type(exc).__name__}", flush=True)
                continue
            configure_model(selected)
            report["selected"] = asdict(selected)
            print(f"Selected {label}: {selected.endpoint}; synthetic vision/tool check passed", flush=True)
            break
    folder = get_hermes_home()
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "freefall-models.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    if args.configure and not report["selected"]:
        raise SystemExit("No reachable local model passed vision + tool use. Enable the other PC's LAN model server and allow its port through its firewall, then rerun. No cloud fallback was selected.")
    if not args.configure:
        print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
