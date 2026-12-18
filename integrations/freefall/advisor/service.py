"""Compare local models and choose a measured fit without mutating chat prompts."""
from dataclasses import asdict

from integrations.freefall import discovery
from integrations.freefall.advisor.benchmark import benchmark
from integrations.freefall.advisor.catalog import suggestions
from integrations.freefall.advisor.hardware import local_hardware, server_hardware
from integrations.freefall.advisor.preferences import candidates, variant


def winner(rows, priority):
    eligible = [row for row in rows if row.get("benchmark", {}).get("eligible")]
    if not eligible:
        return None
    if priority == "quality":
        return max(eligible, key=lambda row: (row["benchmark"]["passed"], row["parameters_b"], -row["benchmark"]["warm_latency_ms"]))
    return min(eligible, key=lambda row: (row["benchmark"]["warm_latency_ms"], -row["parameters_b"]))


def compare(models, preferences, emit, cancelled):
    local = local_hardware()
    report = {"preferences": asdict(preferences), "local_hardware": local, "servers": [], "results": [], "selected": None,
              "scope": "Up to 8 matching installed vision/tool models; 3 synthetic checks each. General task ability is not established."}
    for model in candidates(models, preferences):
        if cancelled():
            break
        row = {**asdict(model), "variant": variant(model.source_model or model.name)}
        def progress(message, name=model.name):
            emit("discovery", {"phase": "benchmarking", "message": name, "detail": message})
        try:
            verified, metrics = benchmark(model, cancelled, progress)
            row.update(asdict(verified), benchmark=metrics)
            facts = server_hardware(verified, discovery.request, local)
            row["hardware"] = facts
            report["servers"].append(facts)
        except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
            row["check_error"] = str(exc)[:300]
        report["results"].append(row)
        emit("advisor", report)
    report["selected"] = winner(report["results"], preferences.priority) if not cancelled() else None
    endpoints = sorted({model.endpoint for model in models if model.server == "ollama"})
    report["suggestions"] = suggestions(preferences, report["servers"], endpoints)
    emit("advisor", report)
    return report


def activate(row):
    fields = discovery.Model.__dataclass_fields__
    model = discovery.Model(**{key: value for key, value in row.items() if key in fields})
    discovery.configure_model(model)
    return row
