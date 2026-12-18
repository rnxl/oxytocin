# Oxytocin: Hermes + Freefall for Windows

Type to Hermes. Hermes orchestrates the vision and reasoning model; the companion Freefall
fork handles native Windows capture, keyboard and mouse input through a persistent
local MCP process. This is the Skydive-style interaction requested for this fork,
implemented with open-source Freefall. No proprietary Skydive API is required.

## Windows app

The [Oxytocin Windows app](desktop/README.md) includes a chat UI and its runtimes.
Download the installer or portable ZIP from
[Releases](https://github.com/rnxl/oxytocin/releases), then open Oxytocin.
No terminal is required for normal use. The app keeps automatic LAN model
discovery and offers chat history, a screen preview, action history, confirmation
forms, and Stop/Resume controls. Its data is under `%APPDATA%/Oxytocin`.

Open `desktop/ui/index.html` locally for a UI-only browser preview with sample
responses. It has no desktop access.

## Terminal launcher

Clone [Oxytocin](https://github.com/rnxl/oxytocin) and the
[Freefall fork](https://github.com/rnxl/oxytocin-freefall) beside one another on
branch `pre-release`, using `freefall` as the companion checkout's directory name. Install Python 3.11+
and Git, then run in PowerShell from the Hermes checkout:

```powershell
.\Start-Oxytocin.ps1 -Setup
```

Setup uses Hermes' official hash-verified PM runtime and a separate Freefall venv.
At each chat startup the launcher discovers model servers on the connected private
IPv4 network and localhost. It reads Ollama's model metadata, LM Studio's model
catalog, or a generic OpenAI-compatible `/v1/models` list, ranks models by parameter
count and weight size, and chooses the largest model that passes an image/tool
probe. Text-only models and embedding models are excluded. The probe sends a
synthetic two-color image and requires the correct colors through a tool call;
it never sends your desktop during discovery. Model loading can take time.

Run `.\Start-Oxytocin.ps1` next time. Optional parameters:

```powershell
.\Start-Oxytocin.ps1 -DryRun
.\Start-Oxytocin.ps1 -Display 2
.\Start-Oxytocin.ps1 -FreefallDirectory C:\code\freefall
.\Start-Oxytocin.ps1 -ConfigureOnly
.\Start-Oxytocin.ps1 -DiscoverOnly
.\Start-Oxytocin.ps1 -Network 192.168.1.0/24 -Ports '11434,1234,8000,8080,5000,9000'
```

The launcher keeps its default profile in `.freefall-profile` and runtime in
`.freefall-runtime`, both ignored by Git. `-ProfileDirectory` selects an existing
profile if desired. Configuring writes `mcp_servers.freefall` and installs
the `freefall-desktop` skill. A successful discovery also selects the verified
local model and enables native image input in this profile. The launcher preloads that skill and selects the
Freefall MCP, skills and clarification toolsets for this chat. Other Hermes
profiles retain their normal behavior. This profile disables tool-search deferral
and unused MCP resource/prompt wrappers, so the three desktop tools are sent
directly to the model without another search/describe round trip.

The MCP server is registered as trusted local code to avoid an approval round
trip for every mouse/keyboard tool invocation. Freefall's per-command safety
rules and human MCP elicitation remain active. The selected screen's images go
to the model provider configured in Hermes. Screenshots contain the entire
selected monitor, so choose the intended monitor.

## Remote PC discovery

The model server on the other PC must listen on its LAN interface, rather than
only `127.0.0.1`, and its firewall must allow its API port from your LAN. Enable
"Serve on Local Network" in LM Studio; for Ollama, set `OLLAMA_HOST=0.0.0.0:11434`
on the model PC and restart Ollama. A locally stored vision model with tool-call
support is required. Use a context of at least 64K tokens for
Hermes' prompt, tools and images; Ollama's context setting is `OLLAMA_CONTEXT_LENGTH`
on the server. No model is downloaded by this launcher.

Default ports: 11434 (Ollama), 1234 (LM Studio), 8000, 8080 and 5000 (compatible
servers). The default scan covers RFC1918 directly connected subnets; an adapter
larger than /24 is limited to the local /24. At most 512 hosts and 64 concurrent
probes are used. `-Network` and `-Ports` select other private subnets/ports.
Automatic discovery currently supports unauthenticated IPv4 HTTP APIs; a server
requiring authentication or TLS needs manual Hermes provider configuration.

Each startup rescans, so a changed DHCP address is picked up. Model selection is
fixed for that chat to preserve Hermes' context cache; it does not silently switch
models mid-task. Results and probe failures are written to
`.freefall-profile/freefall-models.json`. No successful candidate means startup
stops with an actionable message; no public provider fallback is selected. A
generic compatible API identifies the endpoint, not where its own backend runs.
The terminal launcher's largest-model preference does not guarantee fastest inference. The Windows app instead offers the [model advisor](desktop/README.md#model-advisor), with a saved Standard/Abliterated/Either preference, measured synthetic tasks and warm request timings.

## Latency and limits

`desktop_act` executes a short batch and returns its screenshot in the same
tool call. Hermes can continue from that returned `frame_id` without another
observe call. There is no nested Freefall planner, voice pipeline, model-based
risk scorer or HTTP hop. Model inference/network time still applies; faster
than ChatGPT or Codex requires an end-to-end comparison, not just this design.

Use an unlocked Windows 10/11 desktop. Elevated apps can reject input via UIPI.
Esc twice or physical input during execution stops the desktop connection and
releases held keys. End the chat and start the launcher again to resume after
intervention. Freefall denies unconfirmed actions when elicitation is unavailable.
It checks changed observed targets/focus and rejects reused frame IDs. The
backend uses screenshots rather than a Windows accessibility tree.

## Development verification

The Freefall fork contains contract tests and `scripts/smoke-desktop.py`, which
exercises actual MCP capture and input in a scratch window. This fork tests
profile configuration through Hermes' canonical `scripts/run_tests.sh` runner.
A successful task with a real discovered model is a separate verification step.
