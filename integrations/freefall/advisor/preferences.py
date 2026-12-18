"""Explicit model variant and speed/quality preferences, saved outside conversations."""
from dataclasses import dataclass
import re
from typing import Literal


@dataclass(frozen=True)
class Preferences:
    variant: Literal["standard", "abliterated", "either"]
    priority: Literal["balanced", "speed", "quality"] = "balanced"

    @classmethod
    def parse(cls, value):
        variant, priority = value.get("variant"), value.get("priority", "balanced")
        if variant not in {"standard", "abliterated", "either"} or priority not in {"balanced", "speed", "quality"}:
            raise ValueError("Choose Standard, Abliterated or Either, and a speed/quality preference")
        return cls(variant, priority)


def variant(name):
    name = name.lower()
    if "abliterat" in name:
        return "abliterated"
    if re.fullmatch(r"(?:ollama/|google/|qwen/)?(?:qwen[\d.]+(?:-vl)?|gemma[\d.-]+)(?::[^/]+)?", name):
        return "standard"
    return "unknown"


def matches(model, preference):
    return preference.variant == "either" or variant(model.source_model or model.name) == preference.variant


def candidates(models, preference):
    unique = {}
    for model in sorted(models, key=lambda m: (m.loaded, m.name.startswith("oxytocin/")), reverse=True):
        if model.vision is False or model.tools is False or not matches(model, preference):
            continue
        name = re.sub(r"-[a-f0-9]{8}-ctx64k:latest$", "", model.name.rsplit("/", 1)[-1])
        name = re.sub(r"[^a-z0-9]+", "-", name.lower()).removesuffix("-latest")
        unique.setdefault((model.endpoint, name), model)
    return list(unique.values())[:8]
