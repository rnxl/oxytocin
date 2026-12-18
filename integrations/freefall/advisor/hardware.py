"""Hardware from this PC, and measured model placement from the actual serving PC."""
from __future__ import annotations

import csv
import io
import json
import os
import subprocess
from pathlib import Path
from urllib.parse import urlsplit
from typing import Any

from hermes_platform.resolver import locate_command, system_tool


def local_hardware():
    hardware: dict[str, Any]
    if os.name != "nt":
        return {"source": "unavailable", "ram_gib": None, "gpus": []}
    shell = Path(system_tool("cmd")).parent / "WindowsPowerShell/v1.0/powershell.exe"
    command = ("$c=Get-CimInstance Win32_ComputerSystem; "
               "@{ram_gib=[math]::Round($c.TotalPhysicalMemory/1GB,1); "
               "gpus=@(Get-CimInstance Win32_VideoController|ForEach-Object{@{name=$_.Name}})}|ConvertTo-Json -Depth 4 -Compress")
    try:
        result = subprocess.run([str(shell), "-NoProfile", "-NonInteractive", "-Command", command],
                                capture_output=True, text=True, timeout=15, check=True, creationflags=subprocess.CREATE_NO_WINDOW)
        hardware = json.loads(result.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        hardware = {"ram_gib": None, "gpus": []}
    hardware["source"] = "this_pc"
    gpu_tool = locate_command("nvidia-smi", known_dirs=(str(Path(system_tool("cmd")).parent),)).command
    if gpu_tool:
        try:
            result = subprocess.run([*gpu_tool, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
                                    capture_output=True, text=True, timeout=10, check=True, creationflags=subprocess.CREATE_NO_WINDOW)
            hardware["gpus"] = [{"name": row[0].strip(), "vram_gib": round(float(row[1]) / 1024, 1)}
                                for row in csv.reader(io.StringIO(result.stdout)) if len(row) == 2]
        except (OSError, ValueError, subprocess.SubprocessError):
            hardware["gpu_note"] = "GPU memory could not be read"
    return hardware


def server_hardware(model, request, local):
    host = urlsplit(model.endpoint).hostname
    is_local = host in {"127.0.0.1", "localhost", "::1"}
    report = {"source": "this_pc" if is_local else "remote_server", "host": host,
              "ram_gib": local.get("ram_gib") if is_local else None,
              "gpus": local.get("gpus", []) if is_local else [], "placement": None}
    if model.server != "ollama":
        return report
    try:
        rows = request(model.endpoint.removesuffix("/v1") + "/api/ps", timeout=5).get("models", [])
        row = next((r for r in rows if (r.get("name") or r.get("model")) == model.name), {})
        size, vram = row.get("size", 0), row.get("size_vram", 0)
        if size:
            report["placement"] = {"loaded_gib": round(size / 2**30, 2), "gpu_gib": round(vram / 2**30, 2),
                                   "gpu_fraction": round(min(1, vram / size), 3)}
    except (OSError, ValueError, TypeError):
        report["placement"] = None
    return report
