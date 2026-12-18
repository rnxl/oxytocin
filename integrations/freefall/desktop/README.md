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
models, and compares matching vision/tool models using the model advisor below.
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

## Quality and visible input

Careful is the default for new tasks. It uses at most three predictable actions per batch, lower-temperature generation, real screenshot input, execution receipts, a separate local screen check, and up to two bounded correction attempts. Fast keeps receipt checks but skips the additional screen check. The same Hermes agent and append-only conversation are retained through corrections. Switching quality creates a new task.

A click-through, non-focusing AI pointer appears during desktop action calls and hides when control stops. The cursor pauses synchronously while Freefall captures the real desktop, then resumes without taking focus. Native Windows testing confirmed that the captured pixels exclude the cursor. Native metadata includes the foreground process/title, visible window titles and screenshot-relative pointer coordinates. No full process paths are included.

Successful input is evidence that a command ran, not proof that the task succeeded. Careful’s semantic screen check uses the selected model and can make mistakes. Native website launches require a launch receipt and the requested foreground browser. A matching window title confirms the destination; when Windows reports “Untitled,” the local vision model inspects the screenshot instead. No general accuracy or comparative speed benchmark is established.

The native Windows lock/session guard blocks input while LockApp, LogonUI or an unavailable session prevents desktop interaction. Synthetic vision/tool verification passed with Gemma 4 abliterated 12B. Ollama requests disable hidden thinking for tool reliability and verify the active context through /api/ps. When the original model is served below the 64K window required by Hermes, a successful image/tool probe can create a reusable oxytocin/ profile over the existing local weights with num_ctx 64000. The original model is unchanged. The derived profile is rechecked for image/tool support and a real loaded 64K context before selection. Model downloads are a separate, explicitly confirmed action.

The chat window minimizes before desktop tasks so its own conversation does not cover the target. It returns for human confirmations. Reopen it from the taskbar to read the result; press Esc twice to latch Stop.

Structured desktop actions carry exact text instead of embedding quoted command strings in JSON. The backend retains its legacy lines interface. Exact HTTP(S) browser-navigation batches confirm before input begins, and Windows keyboard shortcuts allow 75 ms for focus changes before the next command.

On Windows, Gemma 4 abliterated 12B completed navigation in an already-open, maximized Chromium window to https://github.com/ in one batch of three native inputs and two captured frames. The completion passed the model screen check and independent browser URL inspection. A first-start browser launch and comparative speed benchmark are not established by this test.

## Native website opening

Explicit single-purpose website requests route to Freefall desktop_open_url. The exact URL and browser are parsed from the typed request; complex tasks retain the Hermes agent path. The native launcher accepts HTTP(S) URLs and a fixed browser choice, locates known Windows browser executables, and launches them through ShellExecute. It accepts no arbitrary executable or shell command from the model. Native receipts and a fresh browser screenshot support completion. Model-proposed website opens request confirmation; a direct typed request already authorizes that exact URL/browser.

The reported failing request `open github on chrominuim` passed through the chat UI with one native launch receipt: about four seconds with a useful window title and fourteen seconds with the additional local screenshot check for “Untitled.” A separate fresh-profile Chromium start reached GitHub in about 1.6 seconds, independently checked through the test browser debug endpoint. These are bounded local measurements rather than an inference-speed comparison.

## Model advisor

The first comparison asks Standard, Abliterated or Either and saves that choice separately from task quality. Unknown custom-model variants are not treated as standard. Abliteration is inferred from model names, so renamed custom weights may require Either. No abliterated preference receives a speed/accuracy bonus.

Each of up to eight matching installed models gets synthetic color/tool, Save-button targeting and unsupported-completion checks. No real desktop screenshots or input commands are used in comparison. The initial color check loads/validates the model and its Hermes context; the median of the two following request durations measures warm end-to-end latency, including image processing and network time. These tiny checks do not establish general intelligence or reliable completion of arbitrary desktop tasks.

Balanced and Speed choose the lowest warm latency among models passing all checks. Quality prefers more parameters among passing models; model size is a tie preference rather than measured general reasoning quality. A failed model remains available through an explicit Use anyway action after image/tool verification. Every model change starts a new chat; old histories and prompts are preserved. Comparison and downloads respect Stop without clearing the desktop Stop latch.

This PC's RAM and GPU names are read from Windows; NVIDIA VRAM is queried through nvidia-smi when available. For another PC, the advisor uses that server's timings and [Ollama's loaded-model size and GPU placement](https://docs.ollama.com/api/ps). Those are not total host RAM/VRAM, and the client PC's hardware is never substituted. Unsupported remote capacity remains unknown.

Untested download suggestions are drawn from [Qwen 3.5](https://ollama.com/library/qwen3.5) and [huihui_ai's abliterated variants](https://ollama.com/huihui_ai/qwen3.5-abliterated), checked 2026-12-18. The conservative memory estimate is download GB × 1.2 + 4 GiB for runtime/context headroom; actual KV/cache use varies by architecture and server settings. Unknown remote capacity stays unknown. Downloads require a human form specifying the exact model and approximate size, run through the discovered private Ollama server's streaming pull API, and are followed by comparison. No weights were downloaded during development verification. LM Studio models can be compared; additional weights must be installed through LM Studio itself.

Comparisons persist for 24 hours under the app profile, keyed by preferences and the discovered endpoint/name/size/digest inventory. A cached chosen model gets a fresh image/tool/context check, cached timings are labeled, and Benchmark and recommend always reruns all checks. Endpoints and results stay in the private app profile, outside the source/package.
