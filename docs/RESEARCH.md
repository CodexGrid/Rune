# Rune — Technology Scan (Aug 2026)

The research behind `PLAN.md`. Each section: what it is, what matters for a
constrained handheld, and the call we made. Sources at the bottom.

---

## 1. Decky Loader — the host platform

- By 2026 Decky (stable **v3.2.6**, Jun 2026) is the de-facto extension backbone
  for handheld SteamOS (Steam Deck, Legion Go, Bazzite).
- **How it works:** injects a **React UI into Steam's Big-Picture CEF** and runs
  a **lightweight backend service alongside** it. It does **not** patch or
  replace Steam's own files — a big reason it's considered low-risk.
- **Plugin anatomy:**
  - Frontend: **React + TypeScript** using **`@decky/ui`**, rendered in Steam's
    CEF (so it's gamepad-navigable for free via Steam's focus system).
  - Backend: a **Python `main.py`** entry point talking to the `decky` module,
    with **`plugin.json`** for metadata. **The backend runs as a root systemd
    service** — this is what enables real system operations.
  - Transport: a **JSON-RPC-over-WebSocket** protocol. Frontend uses
    `callable` to invoke Python procedures and `addEventListener` for backend
    push events.
  - Registration: the **Tabs Hook** injects the plugin into the Quick Access
    Menu; the **Router Hook** can register custom routes.
- **Caveats:** plugins can be removed by OS upgrades (esp. preview channel);
  containerized/`$HOME` changes are more durable than rootfs edits. 2026 Decky
  adds automated security scanning + digital signing + a permission system.

**Call:** Build as a Decky plugin exactly along these lines — `@decky/ui` React
frontend, Python root backend, `callable`/events transport. The root backend is
both our superpower (real system control) and our biggest security
responsibility (→ Policy layer).

## 2. Agent harness — pi vs Goose

### pi (Armin Ronacher / Mario Zechner) — **chosen philosophy**
- Sub-**1,000-token** system prompt (vs 7–10k for others). Four tools:
  **read/write/edit/bash**.
- **Lazy skills:** each skill is **one line in context** every turn; the full
  payload loads only when invoked by name or auto-detected. This is the key
  trick for keeping context (and cost/latency) tiny on a handheld.
- **Extend-yourself** model: instead of installing extensions, you ask the agent
  to write a new skill. **No MCP** by design — MCP tools must load at session
  start, which breaks pi's hot-reload story.
- **It's a library, not just a CLI:** *"a collection of little components you can
  build your own agent on top."* OpenClaw is built on it; Armin also built a
  Telegram bot on it. Sessions are **trees** (branch/navigate), with custom
  messages persisted for extension state, and **hot reloading**.
- Provider-agnostic via a `models.json` (baseUrl / api type / apiKey), incl.
  local via Ollama.

### Goose (Block) — **considered, not chosen as core**
- Rust, three layers (Interface / Agent / Extensions), **MCP-native** (70+
  extensions, 30+ providers), **headless mode** (`goose run --no-session -t`).
- Low resource use for what it is, but it's **MCP-maximalist** (always-resident
  tools) and a separate Rust binary to bundle and supervise.

**Call:** Adopt **pi's design** — tiny prompt, four tools, lazy skills,
extend-yourself — reimplemented **in Python inside the Decky backend** so we
ship no second runtime. Keep "bundle pi as a Node sidecar" and "Goose as an
alternate engine" as documented future options (see `DECISIONS.md`).

## 3. The brain — remote subscriptions (priority order) + a usable local 4th

- Provider priority is fixed: **Claude → Codex → GLM → local**. Claude primary;
  normalize the abstraction against Anthropic `tool_use` first.
- **Local 4th option:** the constraint isn't just "fits in RAM," it's "can
  *tool-call* reliably." As of Aug 2026, sub-2B models mostly can't do agentic
  function-calling well; **4B is the practical floor**. Pick: **Qwen3.5 4B**
  (Q4_K_M, ~3GB) — the recommended single small CPU/APU model for chat + light
  coding + structured extraction + tool use. A **Gemma 4 E4B / ~1.7B** variant
  covers tight-RAM/in-game. Bigger agentic models (GLM-5.1, Qwen3 30B-a3b, etc.)
  are out of budget on the APU.
- Run local via **llama.cpp + Vulkan** on the RDNA APU — vendor-neutral, matches
  the old orb's Vulkan-first instinct. **Off by default, on-demand only.**

**Call:** Claude-first provider abstraction; local **Qwen3.5 4B** is an
opt-in, on-demand fallback, never resident by default; complex work → Claude.

## 4. Voice

### STT — the 2026 landscape, filtered by the APU + live-agent constraint
Plain Whisper is a batch transcriber, not a live-agent front end. For a handheld
voice agent the axis is streaming latency + footprint:
- **Moonshine v2 (Ergodic Streaming Encoder):** purpose-built for
  latency-critical on-device ASR — **~107ms** latency (Medium ~258ms) vs Whisper
  Large V3's **~11,286ms** same-hardware, smallest model **27MB**, sub-1GB, WER
  **~6.65%**, **streaming-native**. English-primary. The clear on-device default.
- **NVIDIA Parakeet TDT (0.6B v3):** best English WER (**6.32%**), ~3,333×
  realtime — but NeMo/NVIDIA-shaped, a **bulk/GPU** transcriber, not APU-edge
  streaming.
- **Whisper Large V3 Turbo:** broad multilingual, 216× realtime, mature
  ecosystem — but heavy and laggy for real-time on the Go.
- **whisper.cpp tiny/base:** portable runtime (**CPU / Vulkan / AMD / Metal**),
  ~0.5–2s behind live, needs an external VAD (Silero, +200–600ms). The
  vendor-neutral **multilingual fallback**, not the live default.
- **Kyutai STT:** streaming-native, phone/ordinary-machine friendly — a real
  alternative to prototype against Moonshine.
- **Voxtral (Mistral):** strong multilingual ASR, GPU-class.
- Cloud: **Deepgram Flux / Nova-3** <150ms, ~$0.46/hr — optional accuracy upgrade.

**Call (revised):** a **tiered STT pipeline** — **Moonshine v2 as the local
default** (English, real-time, tiny), **whisper.cpp tiny/base (Vulkan)** as the
multilingual/fallback, **Deepgram** as the opt-in premium cloud. GPU-class local
models (Parakeet/Voxtral) are a **future, optional, user-supplied remote
endpoint only** — Rune depends on no external box (see ADR-007). (This
supersedes the earlier "whisper.cpp is the default" call.)

### TTS — the 2026 landscape, filtered by the APU constraint
The blind-test winners are heavy; the Go 2 has a shared-memory APU and no
discrete GPU, often busy with a game. That reshapes the choice:
- **ElevenLabs v3 (GA 2026):** best-sounding, but its higher-fidelity codec
  **can't do real-time** — ElevenLabs themselves route conversational use to
  **Flash v2.5** (~75ms first audio). So for a talking orb the ElevenLabs answer
  is **Flash v2.5, never v3**.
- **Chatterbox (Resemble, MIT):** won a blind test **65.3% vs ElevenLabs 24.5%**,
  clones from 5s, first local model that stops sounding synthetic — but wants a
  **discrete GPU** for real-time.
- **Orpheus 3B (Canopy, Apache-2.0):** emotion tags + cloning, ~200ms streaming,
  but **~8GB VRAM** — a non-starter on a shared-memory APU beside a game.
- **Voxtral (Mistral) / Fish Audio S2 Pro:** beat ElevenLabs in blind evals;
  GPU-class or cloud, not on-device-real-time on the Go.
- **Kokoro-82M (Apache-2.0):** MOS ~4.2, **~150ms first chunk on GPU / RTF
  ~0.03**, runs on CPU too, tiny. The **best quality-per-watt that actually runs
  real-time on the APU** — a clear step above Piper.
- **Piper:** real-time on an RPi 5, 30+ langs, minimal RAM — robotic but the
  bulletproof low-power fallback.

**Call (revised):** a **tiered TTS pipeline** — **Kokoro-82M as the local
default**, **Piper** as the battery/offline-tiny fallback, **ElevenLabs Flash
v2.5** (not v3) as the opt-in premium cloud. GPU-class local models
(Chatterbox/Orpheus/Voxtral) are a **future, optional, user-supplied remote
endpoint only** — Rune is fully standalone and depends on no external box
(see ADR-007). Stream per-sentence; push-to-talk on a paddle with barge-in.

## 5. SteamOS system operation

- Root is an **immutable btrfs** fs; `steamos-readonly` toggles it. Best
  practice: **avoid disabling it**; prefer `$HOME`, **flatpak**, and the
  supported daemons. Rootfs edits **may be reverted by OS updates** → wrap +
  warn + offer reapply-on-boot.
- Handheld controls: **`steamos-manager`**, **`hhd` (handheld daemon)**, and
  Legion-specific bits via the **LegionGoRemapper** Decky plugin (TDP, fan,
  gyro, RGB). Controllers work best in **X-input** mode.
- **Legion Go 2:** launched ~**June 2026** with a **SteamOS** option (Ryzen Z2
  Extreme, OLED, detachable controllers with **3 gyros**, trackpad, rear
  paddles, dual LED rings). New platform → expect some daemon/driver immaturity.
- **Emulators:** **EmuDeck** is the orchestration standard (`chmod +x
  EmuDeck.sh; ./EmuDeck.sh`, plus non-interactive/CLI use) + **Steam ROM
  Manager** for library art and non-Steam shortcuts. Update cadence ~monthly.

**Call:** A **Policy/Skill executor** in the root backend with an allow-listed,
arg-validated skill catalog; **dry-run → on-device confirm → audit log →
rollback note** for every mutation; non-destructive paths preferred; EmuDeck +
Steam ROM Manager for emulation; `steamos-manager`/`hhd`/LegionGoRemapper for
hardware.

---

## Sources

- Decky Loader: [DeepWiki](https://deepwiki.com/SteamDeckHomebrew/decky-loader) ·
  [Releases (v3.2.6)](https://github.com/SteamDeckHomebrew/decky-loader/releases) ·
  [Decky + Bazzite 2026](https://windowsnews.ai/article/decky-loader-and-bazzite-2026-the-extensible-backbone-of-handheld-pc-gaming.404319)
- pi: [Armin Ronacher — "Pi: The Minimal Agent Within OpenClaw"](https://lucumr.pocoo.org/2026/1/31/pi/) ·
  [Pinggy — Best Open Source CLI Coding Agents 2026](https://pinggy.io/blog/best_open_source_cli_coding_agents/) ·
  [awesome-cli-coding-agents](https://github.com/bradagi/awesome-cli-coding-agents)
- Goose: [Goose Docs](https://block-goose.mintlify.app/) ·
  [The AI Agent Index — Goose](https://theaiagentindex.com/agents/goose)
- Local models: [HuggingFace — Open LLMs to run locally 2026](https://huggingface.co/blog/daya-shankar/open-source-llm-models-to-run-locally) ·
  [PromptQuorum — Mobile LLM: Phi-4 Mini vs Gemma 3 vs SmolLM](https://www.promptquorum.com/power-local-llm/mobile-llm-models-phi4-gemma-smollm) ·
  [PreMai — Best Lightweight LMs 2026](https://www.premai.io/blog/best-lightweight-language-models-worth-running/) ·
  [InsiderLLM — Function-calling local LLMs: Qwen 3.6 / Gemma 4](https://insiderllm.com/guides/function-calling-local-llms/) ·
  [KDnuggets — Small LMs for agentic tool calling](https://www.kdnuggets.com/5-small-language-models-for-agentic-tool-calling)
- STT: [Codersera — faster-whisper vs whisper.cpp 2026](https://codersera.com/blog/faster-whisper-vs-whisper-cpp-speech-to-text-2026/) ·
  [Deepgram — Best STT APIs 2026](https://deepgram.com/learn/best-speech-to-text-apis-2026) ·
  [Moonshine v2 paper (arXiv)](https://arxiv.org/html/2602.12241v1) ·
  [onResonant — Moonshine vs Parakeet vs Whisper 2026](https://www.onresonant.com/resources/local-stt-models-2026) ·
  [modelslab — Moonshine vs Whisper real-time 2026](https://modelslab.com/blog/audio-generation/moonshine-vs-whisper-asr-real-time-speech-2026) ·
  [BibiGPT — Parakeet vs Whisper 2026](https://bibigpt.co/en/blog/posts/parakeet-vs-whisper-transcription) ·
  [Northflank — Best open STT 2026](https://northflank.com/blog/best-open-source-speech-to-text-stt-model-in-2026-benchmarks) ·
  [whisper.cpp streaming (DeepWiki)](https://deepwiki.com/ggml-org/whisper.cpp/3.3-streaming-applications)
- TTS: [Picovoice — On-device TTS Benchmark 2026](https://picovoice.ai/blog/on-device-tts/) ·
  [PromptQuorum — Local Voice Assistant 2026](https://www.promptquorum.com/power-local-llm/build-local-voice-assistant-2026) ·
  [explainX — Kokoro Local CPU TTS 2026](https://explainx.ai/blog/kokoro-local-cpu-tts-openai-compatible-guide-2026) ·
  [FindSkill — Chatterbox 65.3% beats ElevenLabs](https://findskill.ai/blog/best-open-source-tts-2026/) ·
  [Inworld — ElevenLabs v3 review (v3 can't do real-time)](https://inworld.ai/resources/elevenlabs-v3-review) ·
  [Waboom — v3 vs Flash v2.5](https://www.waboom.ai/blog/elevenlabs-v3-vs-flash-voice-agents) ·
  [GIGAGPU — TTS latency benchmarks](https://gigagpu.com/tts-latency-benchmarks/) ·
  [LocalAIMaster — Orpheus setup (~8GB VRAM)](https://localaimaster.com/blog/orpheus-tts-setup-guide)
- SteamOS / hardware: [steamos-readonly man](https://linuxcommandlibrary.com/man/steamos-readonly) ·
  [DeepWiki — Read-Only FS Control](https://deepwiki.com/pattontim/steamos-customizations/5.1-read-only-filesystem-control) ·
  [brokkr.net — editing the Deck's read-only fs](https://brokkr.net/2022/07/04/yes-you-can-make-changes-to-the-steam-decks-read-only-file-system/) ·
  [LegionGoRemapper](https://github.com/aarron-lee/LegionGoRemapper) ·
  [legion-go-tricks](https://github.com/aarron-lee/legion-go-tricks)
- Emulation: [EmuDeck on Steam Deck 2026](https://shattered.io/emudeck-steam-deck-setup/)
