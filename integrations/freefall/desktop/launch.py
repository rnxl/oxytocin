"""Activate the dependency directory shipped with Oxytocin, then enter Hermes."""

import json
import os
import runpy
import site
import sys
from pathlib import Path

def main():
    root = Path(os.environ["OXYTOCIN_APP_ROOT"])
    descriptor = json.loads(Path(os.environ["OXYTOCIN_RUNTIME_FILE"]).read_text(encoding="utf-8"))
    site.addsitedir(str((root / descriptor["hermes_dependencies"]).resolve()))
    sys.path.insert(0, str((root / descriptor["hermes_source"]).resolve()))
    runpy.run_module("integrations.freefall.desktop.backend", run_name="__main__")


if __name__ == "__main__":
    main()
