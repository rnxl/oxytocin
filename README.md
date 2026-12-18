<p align="center"><img src="integrations/freefall/desktop/ui/icon.png" alt="Oxytocin icon" width="88"></p>

# Oxytocin

**Oxytocin is a Windows chat app forked from [Nous Research's Hermes Agent](https://github.com/NousResearch/hermes-agent).** Type a task, and Hermes uses a local vision model to see and operate your desktop through our [Freefall fork](https://github.com/rnxl/oxytocin-freefall). The app includes its own Python runtime, so using it does not require PowerShell or a separate Python installation.

The interface uses solid graphite surfaces, a chat workspace, a desktop preview, an action history, saved conversations, and a persistent Stop control. Automatic discovery searches your PC and connected private network for Ollama, LM Studio, and compatible model servers. A model advisor asks whether you want Standard, Abliterated or Either, then compares vision/tool use, click targeting, completion accuracy and response time. It never selects a public provider as a fallback.

[Download for Windows x64](https://github.com/rnxl/oxytocin/releases) · [Setup and technical details](integrations/freefall/README.md) · [UI preview source](integrations/freefall/desktop/ui/index.html)

## Open the app

1. Download **Oxytocin-Setup-x64.exe** from Releases and install it. Open Oxytocin from the desktop or Start menu. The portable ZIP also works: extract it completely, then open `Oxytocin.exe`.
2. On the PC hosting your vision model, enable serving on the local network and allow the server's API port through its firewall. The model needs image input and tool-call support.
3. Open **Local models**, choose **Standard**, **Abliterated** or **Either**, then click **Benchmark and recommend**. Choose Balanced, Speed or Quality. Once a model connects, type a task. **Stop** interrupts the task and releases desktop input; control resumes only when you choose Resume.

The browser version is an interactive **UI preview with sample responses and a sample screen**. It has no access to your desktop or model server. The Windows build is an unsigned early release for an unlocked Windows 10/11 x64 desktop.

## Reliable desktop actions

Explicit website requests such as `open github on chrominuim` use a native Windows browser launcher. It finds the installed browser and opens the URL without model-generated keystrokes, including when the browser is closed. Compound tasks continue through Hermes. Simple URL requests are authorized by the typed request; model-proposed URL launches still use the app confirmation flow.

The visible AI pointer follows real input while the agent acts. **Careful** mode is the default: short action batches, native execution receipts, a fresh screenshot check by the same local model, and at most two correction attempts. **Fast** skips the extra model check and keeps execution receipt checks. Changing quality starts a new task.

A model saying “done” does not execute input. Oxytocin withholds unverified completion text and reports missing evidence when no action ran. Native website opens require a real launch receipt and the requested foreground browser. A matching title confirms the site; when Windows reports an unhelpful title such as “Untitled,” the local vision model checks the actual screenshot. That model check can still be wrong.

Discovery tests automatic structured tool calling. If it fails, the app shows the reason. On the model server, use the model’s matching chat template and native tool parser. Ordinary text containing a pretend tool call is never executed. For Ollama, a model served below Hermes’ 64K requirement can receive an Oxytocin profile that reuses its existing local weights; the app checks the actual loaded context before selecting it. These checks improve the action loop; they do not retrain the model or guarantee complex task success. Careful mode adds inference calls and favors correctness over speed.

## How it works

The real Hermes `AIAgent` runs behind a sandboxed Electron renderer. A persistent local Freefall MCP process captures the screen and executes native Windows mouse and keyboard input. An action batch returns its resulting screenshot in the same call, avoiding a second observation round trip. Inference speed still depends on your model, its host, and the network; no comparative speed claim is established.

Discovery and comparison send synthetic images to candidate servers. During a desktop task, screenshots of the selected monitor go to the selected server. Default discovery supports unauthenticated HTTP APIs on private IPv4 networks and ports 11434, 1234, 8000, 8080, and 5000. Optional model downloads require a separate confirmation and run on the selected Ollama PC.

## Model advisor

Balanced and Speed select the fastest tested model passing all three checks. Quality prefers the larger model among those passing; this is a size preference, not a general reasoning benchmark. A comparison covers up to eight matching installed models. Models with unknown variants are included only with Either. Abliteration is identified from the model name and does not imply better speed or accuracy.

The advisor shows warm request time and the actual serving PC's model GPU residency where available. Remote APIs do not expose total RAM/VRAM, so the app leaves those unknown rather than using the chat PC's memory. Failed tests stay visible; **Use anyway** explicitly selects a vision/tool-verified model for a new task without calling it recommended. Changing models starts a new conversation and preserves older chats.

**Other models to try** lists Standard and Abliterated Qwen 3.5 options. These are untested suggestions with approximate download sizes and memory estimates, including a 64K context reserve. **Download…** asks before using the model PC's disk and network; the downloaded model is tested before recommendation. Saved comparisons are labeled and reused for up to one day while the endpoint/model inventory is unchanged; the chosen model receives a fresh vision/tool check. Benchmark again refreshes the measurements. See the [advisor details and sources](integrations/freefall/desktop/README.md#model-advisor).

## Forks and attribution

- **Hermes Agent:** [NousResearch/hermes-agent](https://github.com/NousResearch/hermes-agent), MIT. Oxytocin retains the Hermes agent core and its upstream names, APIs, licenses, and contributor history. The original project guide is preserved in [README.hermes.md](README.hermes.md).
- **Freefall:** [walidboulanouar/freefall](https://github.com/walidboulanouar/freefall), MIT. Our Windows backend is [rnxl/oxytocin-freefall](https://github.com/rnxl/oxytocin-freefall).

Oxytocin is an independent fork, not an official Nous Research product. The product name, app icon, installer, repository, and new launcher use Oxytocin; upstream package names remain for compatibility and attribution.

## Development and verification

See the [Windows app build guide](integrations/freefall/desktop/README.md) and [terminal integration guide](integrations/freefall/README.md). Native executable startup, packaged Python, automatic discovery, real screen capture, chat persistence, model controls, and Stop have been exercised on Windows. The web UI has desktop and mobile interaction checks. Gemma 4 abliterated 12B has completed a real desktop navigation task: three native inputs navigated an already-open Chromium window to GitHub, followed by a local-model screen check and an independent browser URL check. This is one bounded task, not a general reliability or speed benchmark.
