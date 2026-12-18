"""Optional model suggestions; memory estimates are never measurements or downloads."""
from urllib.parse import urlsplit

# Registry sizes checked 2026-12-18; estimates include a 64K-context reserve and
# must be confirmed by actual image/tool and memory tests after installation.
SIZES = {"standard": (("4b", 4.0), ("9b", 7.6), ("27b", 20.0), ("35b", 22.0)),
         "abliterated": (("4B", 3.3), ("9b", 6.6), ("27b", 17.0), ("35b", 24.0))}


def suggestions(preferences, hardware, endpoints):
    result = []
    for endpoint in endpoints:
        host = urlsplit(endpoint).hostname
        facts = next((h for h in hardware if h.get("host") == host), {})
        memory = sum(g.get("vram_gib", 0) for g in facts.get("gpus", []))
        variants = ("standard", "abliterated") if preferences.variant == "either" else (preferences.variant,)
        for variant in variants:
            family = "qwen3.5" if variant == "standard" else "huihui_ai/qwen3.5-abliterated"
            for size, gb in SIZES[variant]:
                required = round(gb * 1.2 + 4, 1)
                result.append({"name": family + ":" + size, "endpoint": endpoint, "variant": variant, "download_gb": gb,
                               "estimated_memory_gib": required, "fit": "estimated_gpu_fit" if memory >= required else "unknown" if not memory else "likely_cpu_offload",
                               "source_url": "https://ollama.com/" + ("library/" if variant == "standard" else "") + family})
    return result
