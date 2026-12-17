# Oxytocin Windows app

Oxytocin is a standalone chat app around Hermes' documented `AIAgent` library. The
same graphite HTML/CSS/JS renders in the sandboxed native app and a local
browser preview. Open [ui/index.html](ui/index.html) from the checkout.
The browser preview uses sample data and cannot control a computer.

## Runtime

The Windows app bundles Electron, a relocatable CPython runtime, the Hermes source
and PM-built dependencies, and a separate Freefall dependency directory. Electron
starts Hermes with hidden stdio pipes; a narrow preload API carries chat, model
discovery, desktop screenshots, human confirmations, and Stop events. There is
no HTTP listener or alternate agent loop. App data lives in
`%APPDATA%/Oxytocin`; model history and display messages are saved there.

Automatic discovery uses the shared [discovery implementation](../discovery.py).
It scans localhost and bounded connected private IPv4 subnets, lists available
models, and selects the largest vision/tool model passing a synthetic-image test.
Serving on the model PC's LAN interface and permitting the API port are required.
See [network setup and limits](../README.md#remote-pc-discovery).

## Build on Windows x64

Use the pinned runtime versions in Hermes' PM contract. From a source checkout,
provision Hermes through `Start-Oxytocin.ps1 -Setup -ConfigureOnly`, then stage the
source files you want packaged. Source snapshots use `git ls-files` and exclude
local profiles, caches, test assets, and build output.

1. Use `python -m pm.build_env --source . --out .build/freefall-desktop/hermes-env
   --python <standalone-python.exe> --extra mcp --no-install-project` to prepare
   fresh Hermes dependencies. Do not install into a managed Hermes environment
   with pip.
2. Create a separate Freefall venv at `.build/freefall-desktop/freefall-env` and
   install the companion `oxytocin-freefall` checkout into it. The local checkout
   can retain the folder name `freefall`.
3. Place Electron `v44.10.2`'s official Windows x64 archive and `SHASUMS256.txt` in
   `.build/freefall-desktop`. The builder checks the archive's SHA-256 before use.
   The standalone CPython folder is
   `.freefall-runtime/python-3.14.9+20261021-win32-x64`.
4. Run `python -m integrations.freefall.desktop.build --output release --freefall
   ../freefall`. This creates `release/Oxytocin/Oxytocin.exe` with its icon and
   bundled runtimes. Open the executable directly to use the app.
5. To create the installer, run NSIS `makensis.exe` with
   `/DAPP_PAYLOAD=<absolute release/Oxytocin path>`,
   `/DAPP_ICON=<absolute desktop/ui/icon.ico path>`,
   `/DBUILD_OUTPUT=<absolute release path>`, and `installer.nsi` as the input.
   The installer runs per-user and creates desktop and Start menu shortcuts.

The current binaries are unsigned. Source licenses accompany the bundled
runtime. Upstream module names are preserved; user-facing app branding is
Oxytocin and explicitly identifies the Hermes fork.

## Checks

Run Python integration tests through Hermes' canonical runner:
`scripts/run_tests.sh tests/integrations/freefall`.

For renderer checks, point `OXYTOCIN_PLAYWRIGHT` at a Playwright 1.65 installation
and `OXYTOCIN_CHROME` at Chromium, then run
`node integrations/freefall/desktop/ui-check.cjs` from the repository root.
`node integrations/freefall/desktop/native-check.cjs` exercises the real bundled
executable using an isolated user-data directory. These scripts cover UI
interactions, local model discovery, a real screenshot, and Stop; they do not
substitute for a real model driving a complete desktop task.

`node integrations/freefall/desktop/agent-check.cjs` starts a scripted loopback API
fixture on port 5000 and exercises typed native chat through the real Hermes
engine, an actual MCP screenshot, and the image returned to the model. It uses an
isolated app profile. This verifies the protocol and engine, not model reasoning.
Both native check scripts accept an executable path as their first argument.
