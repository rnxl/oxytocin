"""Reuse labeled comparisons for one day; changed endpoints or model weights invalidate them."""
import hashlib
import json
import time
from dataclasses import asdict


def fingerprint(models):
    rows = sorted((m.endpoint, m.name, m.size_bytes, m.weight_digest) for m in models)
    return hashlib.sha256(json.dumps(rows).encode()).hexdigest()


def read(folder, preferences, models):
    path = folder / "advisor-report.json"
    if not path.exists():
        return None
    report = json.loads(path.read_text(encoding="utf-8"))
    fresh = 0 <= time.time() - report.get("created_at", 0) < 86400
    if fresh and report.get("preferences") == asdict(preferences) and report.get("fingerprint") == fingerprint(models):
        report["cached"] = True
        return report
    return None


def write(folder, report, models):
    report.update(created_at=time.time(), fingerprint=fingerprint(models), cached=False)
    (folder / "advisor-report.json").write_text(json.dumps(report), encoding="utf-8")
