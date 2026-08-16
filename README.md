# Rune

A featherweight, **AI-agnostic handheld agent** that lives *inside* SteamOS Big
Picture as a **Decky plugin**. Summon it with a button, talk or type to it, and
let it actually reach into the system — set up emulators, tune the handheld,
apply SteamOS best-practice tweaks — on a **Lenovo Legion Go 2**.

A spiritual fork of the desktop *Hermes Orb*: same soul (a presence you talk to
that can *do* things, with visible transparency), a completely new body built
for constrained handheld hardware.

> **Status: early scaffold (Phase 0–1).** The design lives in `docs/`; a first,
> **unbuilt/unverified** implementation (Decky plugin + pi-style agent core +
> Claude provider) is in `main.py`, `py_modules/`, and `src/`. See
> [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md) for build steps and exactly what's
> implemented vs stubbed.

## The idea in one breath

- **Lives in Big Picture** as a Decky plugin — QAM panel + a summonable orb
  overlay, drivable with **controller + touch + voice**.
- **Any brain** — Claude, Codex, GLM subscriptions, or a tiny local model. Swap
  in settings, never in code.
- **pi's philosophy** — sub-1k-token prompt, four primitive tools, **lazy
  skills**; the agent can extend itself.
- **Actually operates SteamOS** — emulators (EmuDeck), TDP/gyro/RGB, updates,
  shortcuts — every change **previewed, confirmed on-device, and logged**.
- **Featherweight** — nothing loaded until you summon it; the orb renders 0
  frames when hidden; it should never cost the game frames.
- **Voice + text + web research** as the baseline feature set.
- **Zero-terminal setup** — install from the Decky store, then a guided on-device
  wizard. Paste your API key by scanning a QR with your phone. Never open Konsole.
- **Nothing running during games** — no background daemon, no always-on listener;
  the agent spawns on summon and idle-kills. One-tap **Game Mode** (auto on game
  launch) hard-stops everything; **Full stop** unloads it entirely. Zero frames cost.

## Read the design

| Doc | What's in it |
|---|---|
| [`docs/PLAN.md`](docs/PLAN.md) | **The master plan** — vision, principles, full architecture, SteamOS operation, skill catalog, performance budget, phased roadmap, risks. |
| [`docs/ONBOARDING.md`](docs/ONBOARDING.md) | The **zero-terminal setup wizard** — screen-by-screen first-run flow, phone-pairing for API keys, no Konsole ever. |
| [`docs/RESEARCH.md`](docs/RESEARCH.md) | The Aug-2026 technology scan behind every decision, with sources (Decky, pi, Goose, local models, Moonshine/whisper, Kokoro/Piper/ElevenLabs, SteamOS, EmuDeck, Legion Go 2). |
| [`docs/DECISIONS.md`](docs/DECISIONS.md) | Architecture Decision Records + the open questions that need your call. |

## Architecture at a glance

```
  React/@decky/ui frontend  ─(Decky callable/events)─►  Python root backend
  (QAM panel + orb overlay)                             ├─ Policy / Skill executor
   controller · touch · voice                           └─ pi-style agent core
                                                            └─ providers: Claude · Codex · GLM · local
                                                        voice: Moonshine v2 (STT) · Kokoro-82M (TTS)
```

## Decisions locked

- **Name:** **Rune** (`rune.codexgrid.net`).
- **Agent core:** Python-native (I/O-bound loop, smallest footprint, in-process
  with the Policy layer). — ADR-002
- **Providers:** **Claude → Codex → GLM → local (Qwen3.5 4B)**, Claude wired
  first. — ADR-003
- **Voice:** Moonshine v2 (STT) + Kokoro-82M (TTS) local defaults; cloud tiers
  opt-in; **fully standalone, no external dependency**. — ADR-007
- **Zero-terminal onboarding** with phone-pairing key entry. — ADR-006
- **Nothing running during games:** on-demand agent + one-tap Game Mode / Full
  stop; no background daemon or listener. — ADR-008
- **Repo:** new standalone repo (not a branch of `Orb-Project`).

Design phase complete. Next: **Phase 0 — the Decky skeleton.**
