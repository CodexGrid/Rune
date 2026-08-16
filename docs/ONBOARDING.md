# Rune — Onboarding & Setup (zero-terminal)

The promise: **install from the Decky store, then never touch a terminal, a
config file, or Desktop Mode again.** Setup is a guided, controller/touch/voice
wizard that runs on the Legion Go itself. Everything that would normally need
Konsole — downloading voice models, installing EmuDeck, pasting an API key — is
automated behind the UI with progress and plain-language choices.

Governing rules for the whole flow:
- **Every screen is fully navigable with the sticks/paddles and the
  touchscreen.** Big targets. No tiny checkboxes.
- **Sensible defaults everywhere.** Every step has a recommended option
  pre-selected and a "Skip / do this later" escape. You can reach a working chat
  in under a minute by just accepting defaults.
- **The orb narrates.** Once the brain is connected, the orb can *talk you
  through the rest of setup* — setup itself becomes a conversation.
- **No dead ends.** If something needs a download or a network, we show progress
  and a retry, never an error code that sends you to a forum.

---

## The flow

```
 Install (Decky store)
        │
        ▼
 ①  Welcome ──► ②  Connect a brain ──► ③  Voice (optional) ──► ④  Summon button
                       │                                                │
                       ▼                                                ▼
                 [phone-pairing / device-code / on-screen kbd]    ⑤  Permissions & safety
                                                                        │
                                                                        ▼
                                                                  ⑥  Test drive → Done
```

Steps ③–⑤ are skippable; ① ② ⑥ are the minimum path.

### ① Welcome
One screen. What Rune is, in a sentence, with the orb doing its idle
animation. One button: **Get started**. A small "Restore from backup" link for
reinstalls (see §Reinstall).

### ② Connect a brain — the important one
Pick your AI with big, plain cards: **Claude · Codex/GPT · GLM · Use a local
model (advanced)**. Each card says in one line what it needs ("a Claude
subscription / API key"). Then we need a credential **without a keyboard** —
three ways, best-first:

1. **Phone pairing (recommended, default).** The backend serves a tiny local
   setup page. The screen shows a **QR code + a short URL + a 6-digit code**.
   You open the URL on your **phone or PC** (same Wi-Fi), it asks for the code,
   you paste your API key there once, and the handheld picks it up over the LAN.
   No thumb-typing a 100-char secret on a gamepad. The page is served only
   during pairing, only on localhost/LAN, and closes when done.
2. **Provider sign-in (when available).** If the provider offers an OAuth
   **device-code** flow, we show "go to `provider.com/device` and enter
   `WXYZ-1234`" — the classic TV-login pattern. No key handling at all.
3. **On-screen keyboard (fallback).** Steam's OSK for people who'd rather just
   type it. Always available, never required.

After entry: a **live "Testing connection…" check** that sends one tiny request
and comes back green ("Claude is connected") or with a plain-language fix
("That key looks incomplete — try pairing again"). Keys are stored **backend-only
(0600), never in the frontend**, per ADR-003/005.

Optionally pick a **default model** (pre-selected sensibly per provider) — or
leave it on Auto.

### ③ Voice (optional, one tap to enable)
- **Enable voice?** Big yes/no. If yes, the backend downloads **whisper.cpp
  tiny/base** (STT) and a **Piper** voice (TTS) with a **progress bar** — no
  terminal, no manual model wrangling. Kokoro offered as a "higher quality
  (bigger download)" toggle.
- **Pick a voice** with a **Preview** button that speaks a sample.
- **Mic test:** a live level meter + "say hello" that transcribes back so you
  can see it works.
- Push-to-talk button is chosen in step ④.

### ④ Summon & talk buttons
- **Bind the summon chord** with a **"press the buttons now" capture** (like
  remapping a controller) — e.g. hold a back paddle, or a QAM entry. We show the
  current binding and let you re-press to change. Default pre-bound so you can
  skip.
- **Bind push-to-talk** the same way (default: hold the other paddle).

### ⑤ Permissions & safety
Plain-language, not a legal wall. A few toggles with recommended defaults:
- "**Ask me before changing anything on the system**" — **on** by default
  (the dry-run→confirm gate from ADR-005). Can loosen later per-skill.
- "Allow web research" — on.
- "Allow voice / mic" — reflects step ③.
- "Keep an activity log I can review" — on.
One line each explaining what it means. This screen is where the Policy layer is
made visible and friendly.

### ⑥ Test drive → Done
The orb says hello (voice if enabled) and suggests two starter taps:
**"Set up my emulators"** and **"Ask me anything."** Finishing drops you into
the normal summon overlay. Setup is over; you never saw a terminal.

---

## Optional add-ons (offered later, never blocking)
Surfaced contextually the first time they're relevant, each a guided sub-flow
with progress — **all zero-terminal**:
- **Emulators** — the `setup-emulators` skill drives **EmuDeck + Steam ROM
  Manager** end-to-end from inside the plugin, so you never drop to Desktop Mode
  / Konsole the way manual EmuDeck installs require. Progress + a summary of what
  it added, with the standard confirm gate.
- **Local model** — download Gemma 3 1B / Qwen3 1.7B with a size/speed
  explainer and a progress bar; off unless chosen.
- **More providers** — add a second brain anytime via the same pairing flow.

---

## Reinstall / backup (because Decky can be wiped by OS updates)
SteamOS updates can remove Decky plugins. To keep setup from being a chore twice:
- Settings + skills + (encrypted) secrets are written to a **backup blob in
  `$HOME`** (survives OS updates).
- First launch after a reinstall offers **"Restore from backup"** — one tap puts
  everything back, no re-pairing. This is the "never configure things twice"
  guarantee.

---

## What this means for the build
- Adds a **local pairing web server** (tiny, ephemeral, LAN-only) to the backend
  for secret entry — see ADR-006.
- The backend must own **model/asset downloads with progress events** pushed to
  the frontend (whisper, Piper/Kokoro, local LLMs, EmuDeck).
- The **first-run wizard** is a distinct frontend surface (Router Hook route),
  built in Phase 1.5.
- Onboarding is the acceptance test for principle #7: **if any step ever needs a
  terminal, that step is a bug.**
