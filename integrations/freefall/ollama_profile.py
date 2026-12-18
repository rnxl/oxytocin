"""A reusable 64K Ollama profile over already-local weights; no original is overwritten."""

from __future__ import annotations

import re
from dataclasses import replace


def context_profile(model, request):
    root = model.endpoint.removesuffix("/v1")
    rows = request(root + "/api/tags", timeout=10).get("models", [])
    source = next((row for row in rows if (row.get("name") or row.get("model")) == model.name), None)
    if not source or not source.get("size") or source.get("remote_host"):
        raise ValueError("A 64K profile requires confirmed locally stored model weights")
    info = request(root + "/api/show", {"model": model.name}, timeout=10)
    if info.get("remote_host") or info.get("remote_model"):
        raise ValueError("Cloud-backed Ollama models are excluded")
    digest = str(source.get("digest", "")).removeprefix("sha256:")
    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError("Ollama did not identify the local model weights; configure its 64K context manually")
    base = re.sub(r"[^a-z0-9._-]+", "-", model.name.rsplit("/", 1)[-1].lower())[:48]
    alias = f"oxytocin/{base}-{digest[:8]}-ctx64k:latest"
    existing = next((row for row in rows if (row.get("name") or row.get("model")) == alias), None)
    if existing:
        profile = request(root + "/api/show", {"model": alias}, timeout=10)
        context = re.search(r"\bnum_ctx\s+(\d+)", str(profile.get("parameters", "")))
        if not context or int(context[1]) < 64000:
            raise ValueError("The existing Oxytocin model profile has less than 64K context; it was left unchanged")
    else:
        result = request(root + "/api/create", {"model": alias, "from": model.name,
                         "parameters": {"num_ctx": 64000}, "stream": False}, timeout=90)
        if result.get("status") != "success":
            raise ValueError("Ollama could not create the 64K profile: " + str(result.get("error") or result))
    return replace(model, name=alias, context_length=64000, loaded=False, source_model=model.name)
