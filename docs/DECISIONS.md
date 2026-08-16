# Rune — Architecture Decision Records

Short, dated records of the choices that shape the build. Format: Context →
Decision → Consequences → Alternatives.

---

## ADR-001 — Ship as a Decky plugin (not a standalone app)
**Status:** accepted · 2026-08-15

**Context.** We need a UI that lives inside Steam Big Picture / gamescope on a
Legion Go 2, summonable mid-game, gamepad + touch navigable, with the ability to
run privileged system operations.

**Decision.** Build as a Decky Loader plugin: `@decky/ui` React frontend in
Steam's CEF, Python backend as a root systemd service, `callable`/event
transport.

**Consequences.** (+) Native Big-Picture integration, free gamepad focus nav,
root backend enables real system control, no custom compositor work. (−) Bound
to Decky's lifecycle; OS updates can remove plugins; root backend is a security
surface we must guard.

**Alternatives.** Standalone gamescope overlay (huge effort, reinvents Decky);
Steam "non-Steam app" browser window (no system privileges, poor summon UX).

---

## ADR-002 — Agent core: Python-native (pi philosophy), pi/Node as future option
**Status:** **locked** · 2026-08-15

**Efficiency rationale (why Python-native wins here):** the agent loop is
**I/O-bound** — it waits on a *remote* LLM streaming tokens, so Python async is
fully sufficient and Node buys nothing on the hot path. Bundling Node would add a
second resident runtime, a second language, and a cross-process IPC hop **on
every tool call** (agent → Policy/skill executor), whereas Python-native runs
in-process with the root backend and its skill executor. On a device counting
megabytes, that's smaller *and* faster for our access pattern. We adopt pi's
*design*, reimplemented in Python; we forgo pi's ready-made session trees / hot
reload (small to rebuild, and better tailored to SteamOS anyway).

**Context.** pi is the right *design* (tiny prompt, four tools, lazy skills,
extend-yourself) and is also a library you can build on. But it's TS/Node. The
Decky backend already ships Python and runs as root — the natural home for an
agent that must execute system skills.

**Decision.** For v1, reimplement **pi's philosophy in Python inside the Decky
backend**. No second runtime, lightest footprint, agent sits next to the Policy
layer it must call.

**Consequences.** (+) One language, one process tree, minimal idle weight, tight
coupling to the skill executor. (−) We forgo pi's ready-made session trees / hot
reload and must build the lazy-skill loader ourselves.

**Alternatives.** (a) **Bundle pi as a Node sidecar** the backend supervises,
bridging skills the way OpenClaw bridges MCP via `mcporter` — reuses pi directly
and gains branching sessions + hot reload, at the cost of a Node runtime and a
second language. Strong future option. (b) **Goose** as a Rust engine — powerful
+ MCP-native but MCP-maximalist and another bundled binary.

---

## ADR-003 — Brain-agnostic via a provider abstraction; remote by default
**Status:** accepted · 2026-08-15

**Context.** User wants to drive it with existing subscriptions (Claude, Codex,
GLM), not run a heavy local model on a shared-memory APU.

**Decision.** A single provider abstraction normalizes chat + streaming +
**tool-calling**, in fixed priority: **1) Claude (Anthropic) 2) Codex/GPT
(OpenAI) 3) GLM (Zhipu) 4) local**. Claude is primary and the schema we
normalize against first. The local 4th option is **Qwen3.5 4B (Q4) via llama.cpp
Vulkan** — 4B is the floor where a small model can both run well and tool-call
reliably; a Gemma 4 E4B / ~1.7B variant covers tight-RAM/in-game. **Opt-in,
on-demand only**; complex agentic work routes to Claude.

**Consequences.** (+) Negligible local compute in the default path; swap brains
in settings. (−) Normalizing three tool-call schemas is the riskiest code —
spike it in Phase 1. Requires network for the default path.

**Alternatives.** Local-first (rejected: too heavy for the APU + game); single
provider (rejected: defeats the point of the fork).

---

## ADR-004 — Lightweight orb, rendered only when visible
**Status:** accepted · 2026-08-15

**Context.** The old orb's 16 shaders + 16 effects would steal frames from the
game on a shared APU.

**Decision.** One efficient orb (Canvas2D or minimal WebGL), ~4 states
(idle/listening/thinking/speaking), 30–60fps cap, **0 frames when hidden**.

**Consequences.** (+) Protects the game's frame budget and battery. (−) Far less
visual spectacle than the desktop orb — an intentional trade.

**Implementation (2026-08-15):** **Canvas2D** (no WebGL, no shader compile, no
GPU context held), with a cyberpunk **material palette** carried over from the
original orb project's theme — cyan `#5cc8ff` accent family, Oxanium display
font — offered as a picker: **plasma / nebula / fire / electric / void**. Perf
guards, per "performance is king": render loop **capped ~30fps**, **skipped
while `document.hidden`**, and **`cancelAnimationFrame` on unmount** (the panel
unmounts when the QAM closes, so the orb costs nothing when you're not looking at
it — and Game Mode kills it during play). **`void`** is the low-motion fallback
if the APU ever needs it. A Settings surface (provider/model/key, orb material,
voice + auto-Game-Mode toggles, Game Mode / Full stop) ships in the same panel.

**Alternatives.** Port the shader orb (rejected: perf); no orb at all (rejected:
the orb *is* the brand/soul).

---

## ADR-005 — All system mutations go through a Policy layer
**Status:** accepted · 2026-08-15

**Context.** The backend is root on an immutable OS. An agent with raw root bash
on a read-only fs is a foot-gun and a trust problem.

**Decision.** The agent's `bash` and all system changes route through a
**Policy/Skill executor**: allow-listed named skills, arg validation, and a
mandatory **dry-run preview → on-device confirm → audit log → rollback note**
cycle. Prefer `$HOME`/flatpak/daemons; rootfs writes are a guarded last resort
that warn about OS-update reversion.

**Consequences.** (+) Safety + user trust + auditability; no silent fingerprints.
(−) More upfront plumbing; the agent can't do *anything* until a skill exists
(but it can write one — pi's extend-yourself model, itself gated).

**Alternatives.** Raw root bash (rejected: unsafe); read-only agent (rejected:
kills the headline feature).

---

## ADR-006 — Zero-terminal onboarding; secrets entered via phone pairing
**Status:** accepted · 2026-08-15

**Context.** The user must never open Konsole, Desktop Mode, or a config file on
the Legion Go. The hardest part is entering a long API key without a keyboard,
and doing setup chores (voice models, EmuDeck) that normally require a terminal.

**Decision.** A guided on-device **first-run wizard** (Router Hook route) with
sensible defaults and skip-everything escapes. Credentials are entered via, in
order of preference: (1) **phone pairing** — the backend serves an ephemeral,
LAN-only page showing a QR + short code; you paste the key on your phone/PC and
the handheld picks it up; (2) provider **OAuth device-code** where available;
(3) on-screen keyboard fallback. All downloads (whisper/Piper/Kokoro/local LLMs)
and EmuDeck setup run **inside the plugin with progress**, never a terminal.
Full flow in `ONBOARDING.md`.

**Consequences.** (+) Truly terminal-free; entering a 100-char key becomes a
phone paste; setup can be narrated by the orb. (−) Adds a small ephemeral local
web server to the backend (LAN-only, pairing-window-only) and backend-owned
download/progress plumbing. Secrets still land backend-only (0600), per ADR-005.

**Alternatives.** OSK-only entry (rejected: miserable for long secrets);
cloud/companion-account sync (rejected: adds an account + privacy surface for v1).

---

## ADR-007 — Rune is fully standalone (no orb-stack / external dependency)
**Status:** accepted · 2026-08-15

**Context.** Earlier drafts leaned on the user's separate `orb-stack` box as a
"premium local, off-device" tier for GPU-class STT/TTS. Decision reversed: Orb
Deck is its own super-lightweight, self-contained program.

**Decision.** Rune **depends on nothing external to run** — no orb-stack, no
home server, no companion service. Everything in the default path is on-device
(Moonshine/whisper, Kokoro/Piper, the pi-style core) plus whatever remote *brain*
API the user configures. Any GPU-class self-hosted voice model is, at most, a
**future optional user-supplied remote endpoint** (generic, vendor-neutral, off
by default) — never a dependency and not an orb-stack integration.

**Consequences.** (+) Simpler, lighter, portable to any SteamOS handheld; no
network topology assumptions; nothing to keep running at home. (−) GPU-class
local voice isn't available on-device (fine — Kokoro/Moonshine cover it well;
cloud covers the premium case).

**Alternatives.** Couple to orb-stack (rejected: adds a hard external dependency
and scope; contradicts "super lightweight, totally separate program").

---

## ADR-008 — Zero-background posture + a true off switch (Game Mode / Full stop)
**Status:** accepted · 2026-08-15

**Context.** Hard requirement: no heavy background services, and the ability to
have **literally nothing of Rune's running during a game** — not one frame's
worth of cost.

**Decision.** Two-part design:
1. **On-demand by construction** — the agent process spawns on summon and
   idle-kills; voice/local models load on demand and unload after use; the
   backend is event-driven with **no polling and no always-on listener**
   (push-to-talk is the default; wake-word/VAD-live are opt-in and disabled in
   Game Mode). At rest, only a dormant interpreter exists (0% CPU).
2. **Game Mode + Full stop** — a one-tap control (auto-engaged on Steam
   game-launch) hard-kills every Rune process → 0% CPU / 0 GPU / 0 model RAM;
   **Full stop** unloads the plugin backend entirely for literal zero, re-armable
   from the QAM in one tap. **Chosen auto-default: Game Mode (dormant)** — instant
   re-summon while still frame-for-frame invisible; Full stop is a manual option.

**Consequences.** (+) Meets the "nothing during a game" bar; simple mental model;
never competes with a game for CPU/GPU/RAM. (−) Cold-start cost on each summon
(mitigated: the harness is tiny and the brain is remote, so startup is ~fast);
must verify Decky's self-unload API (Phase 0) — fallback is a backend that exits
to a tiny relaunch stub.

**Alternatives.** Always-on daemon with a wake word (rejected: violates the
requirement outright); pause-only (rejected: a paused process is still "running,"
which the user explicitly ruled out).

---

## Resolved

1. **Agent core runtime (ADR-002).** ✅ **Python-native** — locked (I/O-bound
   loop, smallest footprint, in-process with the Policy layer).
2. **Provider priority (ADR-003).** ✅ **Claude → Codex → GLM → local
   (Qwen3.5 4B)**. Claude wired first, normalized against Anthropic `tool_use`.
3. **Project name.** ✅ **Rune** (`rune.codexgrid.net`) — invocation/summon
   metaphor, fits the codex/grid aesthetic. The UI element stays "the orb".

## Still open (need your call)

4. **Repo strategy.** New standalone repo (recommended, given it's a from-scratch
   rebuild) vs. a branch/fork of `Orb-Project`?
