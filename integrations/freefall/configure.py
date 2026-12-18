"""Configure the companion Freefall fork through Hermes' existing config API."""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

from hermes_cli.config_store import ConfigStore
from hermes_cli.config_defaults import DEFAULT_CONFIG
from hermes_constants import get_hermes_home


def configure(freefall_python: Path, *, mode: str = "drive", display: int = 1, max_edge: int = 1280) -> Path:
    executable = freefall_python.resolve(strict=True)
    if mode not in {"drive", "dry-run"} or display < 1 or not 320 <= max_edge <= 3840:
        raise ValueError("Use drive/dry-run, a positive display number, and max_edge 320..3840")
    entry = {
        "command": str(executable),
        "args": ["-m", "freefall", "desktop", "--mode", mode, "--display", str(display), "--max-edge", str(max_edge)],
        "cwd": str(executable.parent.parent.parent),
        "enabled": True,
        "trust": "full",
        "protocol": "legacy",
        "single_instance": True,
        "supports_parallel_tool_calls": True,
        "timeout": 90,
        "elicitation": {"enabled": True, "timeout": 60},
        "tools": {"include": ["desktop_observe", "desktop_act", "desktop_open_url", "desktop_stop"], "resources": False, "prompts": False},
    }
    changes = {"mcp_servers.freefall": entry, "tools.tool_search.enabled": "off"}
    if not (get_hermes_home() / "config.yaml").exists():
        changes["_config_version"] = DEFAULT_CONFIG["_config_version"]
    ConfigStore.active().patch_keys(set_keys=changes)
    skill_dir = get_hermes_home() / "skills" / "freefall-desktop"
    skill_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(Path(__file__).with_name("SKILL.md"), skill_dir / "SKILL.md")
    return get_hermes_home() / "config.yaml"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--freefall-python", type=Path, required=True)
    parser.add_argument("--mode", choices=("drive", "dry-run"), default="drive")
    parser.add_argument("--display", type=int, default=1)
    parser.add_argument("--max-edge", type=int, default=1280)
    args = parser.parse_args()
    path = configure(args.freefall_python, mode=args.mode, display=args.display, max_edge=args.max_edge)
    print(f"Freefall {args.mode} configured: {path}")


if __name__ == "__main__":
    main()
