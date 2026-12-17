<p align="center"><img src="integrations/freefall/desktop/ui/icon.png" alt="Oxytocin icon" width="88"></p>

# Oxytocin

**Oxytocin is a Windows chat app forked from [Nous Research's Hermes Agent](https://github.com/NousResearch/hermes-agent).** Type a task, and Hermes uses a local vision model to see and operate your desktop through our [Freefall fork](https://github.com/rnxl/oxytocin-freefall). The app includes its own Python runtime, so using it does not require PowerShell or a separate Python installation.

The interface uses solid graphite surfaces, a chat workspace, a desktop preview, an action history, saved conversations, and a persistent Stop control. Automatic discovery searches your PC and connected private network for Ollama, LM Studio, and compatible model servers. It prefers the largest model that passes an image-and-tool-call check; it never selects a public provider as a fallback.

[Try the UI in your browser](https://github.com/rnxl/oxytocin) · [Download for Windows x64](https://github.com/rnxl/oxytocin/releases) · [Setup and technical details](integrations/freefall/README.md)

## Open the app

1. Download **Oxytocin-Setup-x64.exe** from Releases and install it. Open Oxytocin from the desktop or Start menu. The portable ZIP also works: extract it completely, then open `Oxytocin.exe`.
2. On the PC hosting your vision model, enable serving on the local network and allow the server's API port through its firewall. The model needs image input and tool-call support.
3. Open **Local models** to see discovery results or scan again. Once a model connects, type a task. **Stop** interrupts the task and releases desktop input; control resumes only when you choose Resume.

The browser version is an interactive **UI preview with sample responses and a sample screen**. It has no access to your desktop or model server. The Windows build is an unsigned early release for an unlocked Windows 10/11 x64 desktop.

## How it works

The real Hermes `AIAgent` runs behind a sandboxed Electron renderer. A persistent local Freefall MCP process captures the screen and executes native Windows mouse and keyboard input. An action batch returns its resulting screenshot in the same call, avoiding a second observation round trip. Inference speed still depends on your model, its host, and the network; no comparative speed claim is established.

Discovery sends a synthetic image to candidate servers. During a desktop task, screenshots of the selected monitor go to the selected server. Default discovery supports unauthenticated HTTP APIs on private IPv4 networks and ports 11434, 1234, 8000, 8080, and 5000. Models are not downloaded by the app.

## Forks and attribution

- **Hermes Agent:** [NousResearch/hermes-agent](https://github.com/NousResearch/hermes-agent), MIT. Oxytocin retains the Hermes agent core and its upstream names, APIs, licenses, and contributor history. The original project guide is preserved in [README.hermes.md](README.hermes.md).
- **Freefall:** [walidboulanouar/freefall](https://github.com/walidboulanouar/freefall), MIT. Our Windows backend is [rnxl/oxytocin-freefall](https://github.com/rnxl/oxytocin-freefall).
- **Design:** follows [unslop by Damir Sokolovsky (@heydamir)](https://heydamir.design/unslop), CC BY 4.0. The [design record](integrations/freefall/desktop/unslop.md) describes the graphite direction and implementation passes.

Oxytocin is an independent fork, not an official Nous Research product. The product name, app icon, installer, repository, and new launcher use Oxytocin; upstream package names remain for compatibility and attribution.

## Development and verification

See the [Windows app build guide](integrations/freefall/desktop/README.md) and [terminal integration guide](integrations/freefall/README.md). Native executable startup, packaged Python, automatic discovery, real screen capture, chat persistence, model controls, and Stop have been exercised on Windows. The web UI has desktop and mobile interaction checks. A complete task driven by a real local vision model remains unverified because no compatible server was reachable on the test network.
