# Rune — Master Plan

> A featherweight, AI-agnostic handheld agent that lives *inside* SteamOS Big
> Picture as a Decky plugin. Summon it with a button, talk or type to it, and
> let it actually reach into the system — set up emulators, tune the handheld,
> apply SteamOS best-practice tweaks — on a Lenovo Legion Go 2.
>
> Name: **Rune** (`rune.codexgrid.net`). You inscribe a rune to invoke
> something — which is exactly the summon gesture. A spiritual fork of the
> desktop *Hermes Orb*: same soul, completely new body built for constrained
> handheld hardware. (The glowing UI element is still "the orb"; the product is
> Rune.)

Status: **planning**. Nothing here is built yet. This document is the contract
we design against.

---

## 1. What we're building (and what we're deliberately not)

The old orb (`~/orb-project`) is a ~4k-line Python FastAPI bridge plus a single
monster HTML file carrying a **16-shader WebGL orb**. It targets desktop Linux
with a discrete GPU and is welded to Hermes Agent. It is gorgeous and heavy.
None of that survives the fork except the *idea*: a presence you talk to that
can see and do things, with visible transparency into what it's doing.

**Rune is a rebuild with a different center of gravity:**

| Dimension | Old Hermes Orb | Rune (new) |
|---|---|---|
| Host | Desktop browser tab | **Decky plugin inside Steam Big Picture / gamescope** |
| Hardware | NVIDIA/AMD desktop GPU | **Legion Go 2 APU (Ryzen Z2 Extreme, RDNA), shared with the game** |
| Input | Mouse + keyboard | **Controller (X-input) + touchscreen + on-screen keyboard + voice** |
| Brain | Hermes Agent (fixed) | **Any AI — Claude / Codex / GLM subscriptions, or a tiny local model** |
| Orb visual | 16 shaders + 16 effects | **One efficient orb, ~4 states, paused when hidden** |
| Job | Voice/vision companion | **Companion + hands-on SteamOS operator** |
| Weight | "Runs anywhere with a GPU" | **Near-zero idle footprint; nothing loaded until summoned** |

### Non-goals (v1)
- Not a local-first LLM. The default brain is a **remote subscription**. A tiny
  local model is an *optional* fallback, not the plan of record.
- Not a 3D showcase. GPU cycles belong to the game. The orb is tasteful, cheap,
  and pauses when it isn't on screen.
- Not a desktop app. It has no life outside SteamOS Big Picture / gamescope.
- Not MCP-maximalist. We follow pi's stance: a few primitive tools + a curated,
  lazy-loaded skill library beats a bus full of always-resident MCP tools.

---

## 2. Design principles

1. **Lightest thing that works.** Every feature pays rent in idle RAM, GPU
   frames, and battery. Default state = agent asleep, orb not rendering, no
   model resident. Cost is only paid when summoned.
2. **Brain-agnostic by contract.** A provider abstraction normalizes Claude,
   OpenAI/Codex, GLM (Zhipu), and OpenAI-compatible local endpoints. Swapping
   the brain is a settings change, never a code change. (Inherits the old orb's
   vendor-neutral instinct.)
3. **pi's philosophy for the agent.** Tiny system prompt (<1k tokens). Four
   primitive tools (read/write/edit/bash). Many **lazy skills** — one line each
   resident in context, full payload injected only when invoked. The agent can
   *extend itself* by writing new skills.
4. **The OS is immutable — respect it.** SteamOS root is read-only for good
   reasons. Prefer `$HOME`, flatpak, and the supported daemons
   (`steamos-manager`, `hhd`) over poking the rootfs. When a rootfs write is
   truly required, wrap it, warn that OS updates may revert it, and offer a
   reapply-on-boot path.
5. **No silent mutations.** Every system-changing skill runs a **dry-run
   preview → explicit on-device confirm → audit-log** cycle, with a rollback
   note. The agent never leaves fingerprints you didn't approve.
6. **Controller-first, touch-second, keyboard-last.** Everything must be
   drivable with the sticks/paddles and the touchscreen. Text entry falls back
   to Steam's on-screen keyboard; voice is the fast path.
7. **Zero-terminal, zero-config.** You install it from the Decky store and are
   walked through a guided, on-device setup wizard. **You never open Konsole,
   never touch Desktop Mode, never edit a config file, never type a command.**
   Anything that would normally need a terminal (downloading voice models,
   installing EmuDeck, pasting an API key) is automated behind the UI with
   progress and plain-language choices. Setup is a *conversation*, not a
   checklist — the orb can walk you through it out loud. See
   [`ONBOARDING.md`](ONBOARDING.md).
8. **Zero-background; a true off switch.** Nothing heavy is ever resident. The
   agent process **spawns on summon and idle-kills**; voice/local models load on
   demand and unload after use; there is **no polling and no always-on listener**
   anywhere. A one-tap **Game Mode** (auto-triggered when a game launches)
   hard-stops every process so that **during a game there is literally nothing
   of Rune's running** — 0% CPU, 0 GPU, 0 model RAM — with a "full stop" that
   unloads the backend entirely for literal zero. Rune must never cost you a
   single frame. See §3.5.

---

## 3. Architecture

Three layers, mapping cleanly onto how Decky already works (React frontend in
Steam's CEF ↔ a **root** Python systemd backend).

```
 ┌──────────────────────────────────────────────────────────────────────┐
 │  STEAM BIG PICTURE  (gamescope / CEF)                                   │
 │                                                                        │
 │  ┌─────────────────────────┐        ┌──────────────────────────────┐   │
 │  │  SHELL  (React/TS)       │        │  SUMMON OVERLAY               │   │
 │  │  @decky/ui               │        │  translucent orb surface      │   │
 │  │  • QAM panel (orb + fast │        │  • lightweight orb (4 states) │   │
 │  │    actions + status)     │◀──────▶│  • chat transcript            │   │
 │  │  • gamepad-focus nav     │        │  • voice controls / meter     │   │
 │  │  • touch targets         │        │  • "what it's doing" feed     │   │
 │  └────────────┬────────────┘        └──────────────┬───────────────┘   │
 │               │  Decky callable() / addEventListener (JSON-RPC/WS)     │
 └───────────────┼───────────────────────────────────────────────────────┘
                 │
 ┌───────────────▼───────────────────────────────────────────────────────┐
 │  BRIDGE / SUPERVISOR   (Decky Python backend — runs as ROOT)           │
 │                                                                        │
 │  • RPC surface for the frontend (callable methods + pushed events)     │
 │  • secrets store (API keys, 0600, backend-only — never in frontend)    │
 │  • agent process lifecycle (spawn on summon, idle-kill)                │
 │  • ┌───────────────── POLICY / SKILL EXECUTOR ─────────────────┐       │
 │    │  allow-listed SteamOS operations, arg validation,          │      │
 │    │  dry-run preview, confirm-gate, audit log, rollback notes  │      │
 │    └────────────────────────────────────────────────────────────┘     │
 └───────────────┬───────────────────────────────────────────────────────┘
                 │  in-process (or local socket)
 ┌───────────────▼───────────────────────────────────────────────────────┐
 │  AGENT CORE   (pi-style lean loop)                                     │
 │                                                                        │
 │  • <1k-token system prompt                                             │
 │  • tools: read · write · edit · bash*   (*bash routed via Policy)      │
 │  • lazy SKILLS (one line resident; full payload on demand)             │
 │  • PROVIDER LAYER → Claude · OpenAI/Codex · GLM · local (Ollama/llama) │
 │  • optional tiny local model (Gemma 3 1B / Qwen3 1.7B, Vulkan) — off   │
 └───────────────┬───────────────────────────────────────────────────────┘
                 │
        ┌────────┴─────────┐
     whisper.cpp        Piper / Kokoro
     (STT, Vulkan)      (TTS, streaming)
```

### 3.1 Shell (frontend)
- **Stack:** React + TypeScript + `@decky/ui`, built with the Decky plugin
  template (pnpm + the decky CLI). Runs in Steam's CEF, so it is already
  gamepad-navigable via Steam's focus system.
- **Two surfaces:**
  - **QAM panel** — the always-available compact view: orb glyph, connection/
    provider status, a couple of fast actions (mute, switch provider, "summon").
  - **Summon overlay** — the real workspace: bigger orb, chat transcript, voice
    meter, and a minimal activity feed of the agent's tool/skill calls. Invoked
    by a button chord (candidate: QAM button, or a held paddle) so it's reachable
    mid-game.
- **The orb itself** is a *single* efficient renderer (Canvas2D or a minimal
  WebGL shader) with ~4 states: **idle / listening / thinking / speaking**. It
  renders only while visible and throttles to 30–60fps; hidden = zero frames.
  This is the single biggest departure from the old 16-shader orb.
- **Input model:** big touch targets; full controller focus nav; text entry via
  Steam's on-screen keyboard; voice as the fast path (push-to-talk on a paddle).

### 3.2 Bridge / Supervisor (backend)
- Decky runs the backend as a **root systemd service** — that's what makes real
  SteamOS operation possible, and it's exactly why the **Policy layer is the
  safety spine** of the whole system.
- Responsibilities: the frontend RPC surface, secrets, agent lifecycle
  (spawn-on-summon, idle-kill for battery), and the Policy/Skill executor.
- **Policy / Skill executor:** the agent does not get to run arbitrary root
  bash. It calls **named skills** with validated arguments. Each mutating skill:
  1. produces a **dry-run preview** of exactly what it will change,
  2. requires an **explicit on-device confirm**,
  3. writes to an **audit log**,
  4. records a **rollback note** (and, where the change touches rootfs, whether
     it survives an OS update + how to reapply).

### 3.3 Agent Core
- **Recommended:** a lean Python agent loop **embedded in the Decky backend**,
  modeled on pi (tiny prompt, four tools, lazy skills). Python because the Decky
  backend already ships a Python runtime — no second language, no bundled Node,
  lightest footprint. We adopt pi's *design*, not necessarily its *code*.
- **Alternative (documented, not chosen for v1):** bundle **pi itself** (it's
  "a collection of little components you can build your own agent on") as a Node
  sidecar the backend supervises, exposing our skills to it the way OpenClaw
  bridges MCP via `mcporter`. More powerful sessions (branching trees, hot
  reload), but ships a Node runtime and a second language. Kept as a future
  option; see `DECISIONS.md` ADR-002.
- **Tools:** `read`, `write`, `edit`, `bash`. `bash` is not raw root — it is
  routed through the Policy layer. `read/write/edit` are scoped to `$HOME` by
  default and widened only via skills.
- **Skills:** markdown-with-optional-script bundles on disk. One-line
  description resident in context; full instructions injected only when the
  agent invokes the skill by name (or auto-detects need). The agent can author
  new skills. Seed catalog is SteamOS-shaped (see §5).
- **Provider layer:** one client abstraction that normalizes chat + streaming +
  **tool-calling**, in priority order:
  1. **Claude (Anthropic)** — primary. We normalize the abstraction against
     Anthropic's `tool_use` schema first (Phase 1).
  2. **Codex / GPT (OpenAI)** — secondary.
  3. **GLM (Zhipu)** — third, via its OpenAI-compatible endpoint.
  4. **Local** — fourth/offline fallback (below).
  Normalizing the differing tool-call schemas across these is the real work.
- **Local model (4th option):** **Qwen3.5 4B** (Q4_K_M, ~3GB) via **llama.cpp**
  with the **Vulkan** backend on the APU — the 2026 sweet spot for one small
  model that both *runs well* and can *actually tool-call* (sub-2B models mostly
  can't, so 4B is the floor for agentic usefulness). A **Gemma 4 E4B / ~1.7B**
  variant stays available for when RAM is tight or a game is running. **Off by
  default, loaded on demand only.** It's an offline/simple fallback — complex
  agentic work always routes to Claude.

### 3.4 Voice
- **STT:** a **tiered pipeline** (plain Whisper is no longer the right default
  for a *live* voice agent on an edge device):
  - **Default (local, English): Moonshine v2** — Ergodic Streaming Encoder built
    for latency-critical on-device ASR: **~107ms** latency (Medium ~258ms) vs
    Whisper Large V3's ~11s on the same hardware, **27MB** smallest model,
    sub-1GB, WER ~6.65%, **streaming-native** (cleaner endpointing, no bolted-on
    VAD). English-primary — hence the fallback below.
  - **Multilingual / fallback (local): whisper.cpp tiny/base** — Vulkan on the
    APU, CPU fallback. For non-English, or as the mature-ecosystem safety net.
    ~0.5–2s behind live; needs an external VAD (Silero, +200–600ms).
  - **Premium cloud (opt-in): Deepgram Flux / Nova-3** — <150ms, best accuracy
    in noise. Optional, not default.
  - *(Future, optional, not depended on): any user-supplied remote STT endpoint
    (a self-hosted box running Parakeet/Voxtral) — vendor-neutral, off by
    default. Rune ships fully functional without it.)*
- **TTS:** a **tiered pipeline** (the on-device real-time constraint rules out
  the heavyweight blind-test winners on a shared-memory APU):
  - **Default (local): Kokoro-82M** — MOS ~4.2, ~150ms first chunk on the Vulkan
    path (CPU fallback), RTF ~0.03, Apache-2.0, tiny. A large jump over Piper's
    robotic tone while still featherweight. This is the star.
  - **Battery/offline-tiny fallback: Piper** — real-time on an RPi 5, 30+
    languages, minimal RAM/download. Robotic but bulletproof.
  - **Premium cloud (opt-in): ElevenLabs Flash v2.5** — ~75ms first audio.
    **Never v3** for the orb: v3's higher-fidelity codec can't do real-time;
    ElevenLabs themselves say use Flash v2.5 for conversational.
  - *(Future, optional, not depended on): any user-supplied remote TTS endpoint
    (a self-hosted box running Chatterbox/Orpheus for GPU-class voices + cloning)
    — vendor-neutral, off by default. On-device real-time for those is a
    non-starter on the APU (Orpheus ~8GB VRAM; Chatterbox wants a discrete GPU),
    so they only make sense as an optional remote a user opts into.)*
  - Streaming per-sentence throughout, like the old orb.
- **Controls:** **push-to-talk mapped to a paddle is the default** — it means
  the mic only opens while you hold the button, so there is **no always-on
  listener**. VAD "live" mode and **wake-word are opt-in only**, clearly labeled
  as "keeps a lightweight mic listener running," and are **force-disabled in Game
  Mode** (§3.5). Barge-in cancels an in-flight reply.

### 3.5 Lifecycle & Game Mode (the "nothing running during a game" guarantee)
Rune is built so that its resting state costs nothing and its off state is truly
off.

- **On-demand by construction.** The **agent process spawns on summon and
  idle-kills** after a short timeout. **Voice and local models load on demand and
  unload after use.** The backend is **event-driven — no polling, no timers
  spinning, no background listener.** At rest, the only thing that exists is a
  dormant backend interpreter at 0% CPU.
- **Game Mode (one tap, and automatic).** Hard-stops everything: kills the agent
  subprocess, any STT/TTS/local-LLM processes, the (already-ephemeral) pairing
  server, and cancels all work. Result: **0% CPU, 0 GPU, 0 model RAM.** The orb
  renders 0 frames (it already does when hidden). This is the normal
  gaming state.
- **Auto-trigger (chosen default: Game Mode / dormant).** Rune hooks Steam's
  **game-launch lifecycle** so **Game Mode** engages automatically when a game
  starts and restores when you return to the library — you never have to
  remember. Game Mode (not Full stop) is the auto default because it's already
  frame-for-frame invisible (0% CPU/GPU) yet gives an **instant re-summon**;
  **Full stop** stays a manual one-tap for when you want literal zero.
- **Full stop (literal zero).** For "*nothing at all*", a single toggle **unloads
  the plugin backend entirely** — no Rune process of any kind remains — and it
  re-arms from the Quick Access Menu in one tap. (Technical note to verify in
  Phase 0: exact Decky API for a plugin to suspend/unload its own backend; if
  self-unload isn't exposed, the equivalent is the backend exiting to a tiny
  relaunch stub. Either way the guarantee holds.)
- **Why two levels:** a *dormant interpreter* (Game Mode) is already
  frame-for-frame invisible to a game (0% CPU, tens of MB idle RAM), but **Full
  stop** honors the literal "nothing running" bar for anyone who wants it.

---

## 4. SteamOS operation — doing it right

This is the feature that makes Rune more than a chat box, and the one with
the sharpest edges. Ground rules:

- **Default to non-destructive paths.** `$HOME` changes, flatpak installs, and
  the supported daemons (`steamos-manager`, `hhd`/handheld daemon,
  `LegionGoRemapper` patterns for Legion-specific bits) instead of touching the
  rootfs.
- **Rootfs writes are a last resort.** When unavoidable, the skill: disables
  read-only → makes the change → re-enables → **warns it may not survive an OS
  update** → offers a reapply-on-boot systemd unit. Never leave the fs writable.
- **Emulators** go through **EmuDeck** (drive its installer / non-interactive
  CLI) plus **Steam ROM Manager** for library art and non-Steam shortcuts —
  never hand-rolled per-emulator config.
- **Every mutation is previewed, confirmed on-device, and logged.** No
  exceptions. This is both a safety property and a trust property.

---

## 5. Seed skill catalog (illustrative)

Lazy skills, each one line in context until invoked:

- `set-tdp` / `set-fan-curve` — via `steamos-manager` / `hhd`, not raw sysfs.
- `configure-controls` — Legion Go 2 remap / gyro / RGB (LegionGoRemapper
  patterns), X-input aware.
- `add-nonsteam-shortcut` — register an app/emulated title into the library.
- `setup-emulators` — drive EmuDeck + Steam ROM Manager end to end.
- `update-system` — check + apply SteamOS updates safely, warn before reboot.
- `install-flatpak` — preferred app-install path.
- `rootfs-tweak` — the guarded, reversible last-resort rootfs editor.
- `web-research` — search + fetch + summarize (see §6).
- `diagnose` — read logs / status and explain what's wrong.

Each ships with: description (one line), full instructions (lazy), optional
script, required-args schema, dry-run renderer, and a rollback note.

---

## 6. Web research

A first-class capability, implemented as a skill/tool: a **search + fetch +
summarize** loop. Options, cheapest-first: (a) reuse the chosen provider's own
web tool if it has one; (b) a lightweight search API + a fetch-to-markdown step
the agent summarizes. Results are cited back in the transcript so you can see
where an answer came from.

---

## 7. Performance budget (targets, to validate on-device)

| State | Target |
|---|---|
| **In a game (Game Mode / Full stop)** | **Nothing of Rune's running:** 0% CPU, 0 GPU, 0 model RAM. Game Mode leaves only a dormant interpreter (0% CPU, tens of MB); Full stop leaves *nothing*. Auto-engaged on game launch. See §3.5. |
| Idle (not summoned) | Agent process not running; orb rendering **0 frames**; no model resident; backend event-driven (no polling, no listener). Only a dormant interpreter at 0% CPU. |
| Summoned, text | Orb rendering while visible only, 30–60fps cap; brain is remote so local compute is trivial. |
| Summoned, voice | Moonshine v2 (STT) + Kokoro-82M (TTS) on Vulkan, streaming; both fit comfortably in APU headroom. Mic only open on push-to-talk. |
| Local model on | Loaded **on demand only**; unloaded after idle. |

The governing rule: **you should be able to forget it's installed until you
summon it, and it must be capable of running literally nothing during a game.**

---

## 8. Phased roadmap

- **Phase 0 — Skeleton.** Decky plugin scaffold (QAM panel + one backend
  `callable`), repo + build tooling (pnpm + decky CLI + `@decky/ui`), CI. Prove
  the frontend↔backend loop on the device. **Bake in the lifecycle discipline
  from day one:** spawn-on-summon / idle-kill, event-driven backend, no polling.
- **Phase 1 — Text chat MVP.** Provider abstraction wired to **Claude first**
  (normalize against Anthropic `tool_use`), streaming into a controller/touch-
  friendly transcript, session persistence, the pi-style agent loop with
  read/write/edit/bash sandboxed to `$HOME`.
- **Phase 1.5 — Onboarding wizard.** The zero-terminal first-run flow: welcome →
  brain setup (with phone-pairing secret entry) → a working test chat. Ships as
  soon as there's one provider to configure, so the MVP is usable by a human who
  never opens a terminal. See [`ONBOARDING.md`](ONBOARDING.md).
- **Phase 2 — The orb + Game Mode.** Lightweight orb renderer + 4 states, the
  summon overlay + button chord, the minimal activity feed, **and the Game Mode
  kill switch + auto game-launch detection + Full-stop unload (§3.5)** — the
  "nothing running during a game" guarantee ships with the first visible build.
- **Phase 3 — Voice.** Moonshine v2 STT + Kokoro-82M TTS, push-to-talk on a
  paddle (no always-on listener), barge-in, streaming per-sentence.
- **Phase 4 — System skills.** The Policy/Skill executor + audit + confirm gate,
  then the seed catalog: TDP, shortcuts, updates, EmuDeck.
- **Phase 5 — Web research.** Search + fetch + summarize skill with citations.
- **Phase 6 — Multi-provider + polish.** Add Codex, then GLM, then the local
  Qwen3.5-4B fallback; provider routing/fallback, battery/perf tuning, package
  for the Decky store.

Each phase is independently useful and independently shippable.

---

## 9. Risks & open questions

- **Decky can be wiped by SteamOS updates** (esp. preview channel). Document
  reinstall; consider a reapply hook.
- **Self-unload API for Full stop (§3.5)** — verify Decky exposes a way for a
  plugin to unload its own backend; if not, exit-to-relaunch-stub is the
  fallback. Spike in Phase 0.
- **Cold-start on summon** — since nothing is resident, first response after a
  Full stop pays a startup cost. Keep the harness tiny; measure it in Phase 1.
- **gamescope/CEF perf** for even a light orb — validate the frame budget early.
- **Provider tool-calling divergence** (Anthropic vs OpenAI vs GLM) — the
  normalization layer is the riskiest code; spike it in Phase 1.
- **Root backend = large security surface.** The Policy layer must be tight;
  secrets never touch the frontend.
- **Legion Go 2 SteamOS is brand new** (launched ~June 2026) — daemon/driver
  maturity for TDP/gyro/RGB may lag; lean on `hhd` + community plugins.

**Decisions I need from you** are collected in `DECISIONS.md` (§ "Open"). The
two that most change the build:
1. **Agent core runtime** — Python-native (my rec, lightest) vs. bundle pi/Node
   (reuse pi directly).
2. **First provider** to wire up in Phase 1 — Claude, GLM, or Codex.

---

See also: `RESEARCH.md` (the technology scan + citations) and `DECISIONS.md`
(architecture decision records).
