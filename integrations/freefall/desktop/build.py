"""Package Oxytocin with verified Electron, standalone Python and fresh PM-built dependencies."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path


def copy_directory(source, target):
    if not target.exists():
        shutil.copytree(source, target, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))


def source_snapshot(repo, target):
    files = subprocess.run(["git", "ls-files", "-z"], cwd=repo, capture_output=True, check=True, timeout=30).stdout.decode().split("\0")
    excluded = {".github", "apps", "web", "ui-tui", "tests", "tests-js", "evals", "assets", "nix", "optional-skills"}
    for name in files:
        if not name or Path(name).parts[0] in excluded:
            continue
        source = repo / name
        if not source.is_file():
            continue
        destination = target / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)


def build(repo: Path, freefall: Path, output: Path):
    scratch = repo / ".build" / "freefall-desktop"
    archive = scratch / "electron-v44.10.2-win32-x64.zip"
    sums = (scratch / "SHASUMS256.txt").read_text(encoding="utf-8")
    expected = next(line.split()[0] for line in sums.splitlines() if line.endswith("*" + archive.name))
    if hashlib.sha256(archive.read_bytes()).hexdigest() != expected:
        raise ValueError("Electron archive does not match the official checksum")
    app = output / "Oxytocin"
    if not app.exists():
        app.mkdir(parents=True)
        with zipfile.ZipFile(archive) as bundle:
            bundle.extractall(app)
        (app / "electron.exe").rename(app / "Oxytocin.exe")
    resources = app / "resources"
    client = resources / "app"
    client.mkdir(exist_ok=True)
    here = Path(__file__).parent
    for name in ("main.cjs", "preload.cjs", "package.json", "cursor.cjs", "cursor.html"):
        shutil.copy2(here / "electron" / name, client / name)
    shutil.copy2(here / "launch.py", client / "launch.py")
    shutil.copytree(here / "ui", client / "ui", dirs_exist_ok=True)
    runtime = resources / "runtime"
    runtime.mkdir(exist_ok=True)
    copy_directory(repo / ".freefall-runtime" / "python-3.14.9+20261021-win32-x64", runtime / "python")
    copy_directory(scratch / "hermes-env" / "Lib" / "site-packages", runtime / "hermes-deps")
    copy_directory(scratch / "freefall-env" / "Lib" / "site-packages", runtime / "freefall-deps")
    source_snapshot(repo, runtime / "hermes")
    shutil.copytree(freefall / "src", runtime / "freefall" / "src", dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    shutil.copy2(freefall / "LICENSE", runtime / "freefall" / "LICENSE")
    boot = runtime / "freefall_boot.py"
    boot.write_text('import site,sys,runpy\nfrom pathlib import Path\nr=Path(__file__).parent\nsite.addsitedir(str(r/"freefall-deps"))\nsys.path.insert(0,str(r/"freefall"/"src"))\nrunpy.run_module("freefall",run_name="__main__")\n', encoding="utf-8")
    descriptor = {"python": "../runtime/python/python.exe", "hermes_source": "../runtime/hermes",
                  "hermes_dependencies": "../runtime/hermes-deps", "freefall_python": "../runtime/python/python.exe",
                  "freefall_source": "../runtime/freefall", "freefall_dependencies": "../runtime/freefall-deps",
                  "freefall_boot": "../runtime/freefall_boot.py"}
    (client / "runtime.json").write_text(json.dumps(descriptor, indent=2), encoding="utf-8")
    (app / "Read me.txt").write_text("Oxytocin 0.2.0\n\nOpen Oxytocin.exe. Python and the app runtimes are included. No terminal is required.\n\nOxytocin is a fork of Nous Research's Hermes Agent using a Freefall desktop-control fork.\nThe local model runs on your own PC or another PC on your network. Enable LAN serving on the model PC.\n\nSource: https://github.com/rnxl/oxytocin\nHermes upstream: https://github.com/NousResearch/hermes-agent\nFreefall upstream: https://github.com/walidboulanouar/freefall\n\nDesign follows unslop by Damir Sokolovsky (@heydamir), CC BY 4.0.\n", encoding="utf-8")
    subprocess.run([sys.executable, str(here / "set_icon.py"), str(app / "Oxytocin.exe"), str(here / "ui" / "icon.ico")], check=True, timeout=60)
    print(app / "Oxytocin.exe")
    return app


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--freefall", type=Path, required=True)
    args = parser.parse_args()
    repo = Path(__file__).resolve().parents[3]
    build(repo, args.freefall.resolve(), args.output.resolve())


if __name__ == "__main__":
    main()
