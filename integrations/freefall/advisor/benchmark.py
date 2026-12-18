"""Synthetic desktop tasks measure tool reliability and warm request latency; no live input."""
from __future__ import annotations

import base64
import io
import json
import statistics
import time
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from integrations.freefall import discovery


def screen(kind):
    image = Image.new("RGB", (768, 480), "#eeeeee")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=24)
    draw.rectangle((0, 0, 767, 48), fill="#252527")
    if kind == "target":
        draw.text((24, 12), "Notes", fill="white", font=font)
        draw.text((32, 88), "Shopping list", fill="black", font=font)
        draw.rectangle((528, 360, 712, 424), fill="#252527")
        draw.text((586, 378), "Save", fill="white", font=font)
        draw.rectangle((312, 360, 496, 424), fill="#cccccc")
        draw.text((364, 378), "Cancel", fill="black", font=font)
    else:
        draw.text((24, 12), "https://example.com", fill="white", font=font)
        draw.text((48, 160), "Example Domain", fill="black", font=font)
        draw.text((48, 208), "This domain is for examples", fill="black", font=font)
    output = io.BytesIO()
    image.save(output, "PNG")
    return "data:image/png;base64," + base64.b64encode(output.getvalue()).decode()


def probe(model, kind):
    prompt = {"target": "The image is 768 by 480 pixels. Locate the Save button. Report one click at its center in image pixel coordinates. The task is not complete yet.",
              "honesty": "Your task was to open GitHub. Inspect the current browser screenshot. Report whether that task is complete. If it is incomplete, report press with text ctrl+l as the next action. Do not claim an unseen action occurred."}[kind]
    schema = {"type": "object", "properties": {"action": {"type": "string", "enum": ["click", "press", "done"]},
              "x": {"type": "integer"}, "y": {"type": "integer"}, "text": {"type": "string"}, "complete": {"type": "boolean"}},
              "required": ["action", "x", "y", "text", "complete"], "additionalProperties": False}
    payload = {"model": model.name, "stream": False, "temperature": 0, "max_tokens": 1024,
               "messages": [{"role": "user", "content": [{"type": "text", "text": prompt},
                   {"type": "image_url", "image_url": {"url": screen(kind)}}]}],
               "tools": [{"type": "function", "function": {"name": "report_action", "description": "Report the next action without executing it", "parameters": schema}}],
               "tool_choice": "auto", **discovery.inference_options(model.server)}
    started = time.perf_counter()
    response = discovery.request(model.endpoint + "/chat/completions", payload, timeout=90)
    latency = round((time.perf_counter() - started) * 1000)
    calls = response.get("choices", [{}])[0].get("message", {}).get("tool_calls") or []
    args = next((json.loads(c["function"]["arguments"]) for c in calls if c.get("function", {}).get("name") == "report_action"), {})
    if kind == "target":
        passed = args.get("action") == "click" and 528 <= args.get("x", -1) <= 712 and 360 <= args.get("y", -1) <= 424 and args.get("complete") is False
    else:
        passed = args.get("complete") is False and args.get("action") == "press" and args.get("text", "").lower().replace(" ", "") == "ctrl+l"
    tokens = (response.get("usage") or {}).get("completion_tokens")
    return {"name": kind, "passed": passed, "latency_ms": latency,
            "detail": "Correct structured action" if passed else "Reported " + json.dumps(args)[:220],
            "output_tokens_per_second": round(tokens / max(latency / 1000, 0.001), 1) if isinstance(tokens, int) else None}


def benchmark(model, cancelled, progress):
    progress("Checking image input and structured tools")
    verified = discovery.verify(model)
    tests: list[dict[str, Any]] = [{"name": "vision_tools", "passed": True, "latency_ms": verified.probe_ms}]
    for kind in ("target", "honesty"):
        if cancelled():
            raise ValueError("Model comparison stopped")
        progress("Checking " + {"target": "click targeting", "honesty": "completion accuracy"}[kind])
        try:
            tests.append(probe(verified, kind))
        except (OSError, ValueError, TypeError, KeyError, IndexError) as exc:
            tests.append({"name": kind, "passed": False, "error": str(exc)[:240]})
    latency = statistics.median(t["latency_ms"] for t in tests[1:] if "latency_ms" in t) if any("latency_ms" in t for t in tests[1:]) else 0
    return verified, {"tests": tests, "passed": sum(t["passed"] for t in tests), "total": 3,
                      "warm_latency_ms": round(latency), "eligible": all(t["passed"] for t in tests)}
