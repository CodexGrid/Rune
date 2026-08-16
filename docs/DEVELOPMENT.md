# Rune — Development

> ⚠️ **Status: unbuilt / unverified.** The Phase 0–1 scaffold was written on a
> machine without `python3`, `node`, or `pnpm`, so it has **not** been compiled,
> type-checked, run, or installed. Treat everything here as a first draft to
> build and iterate on **on the Legion Go 2 (or a dev box)** — expect to fix
> import names, the exact `@decky/*` API surface, and the EmuDeck/steamos-manager
> command details against the real device.

## Layout

```
rune/
├── plugin.json            Decky plugin metadata
├── package.json           frontend deps + build scripts
├── rollup.config.js       @decky/rollup preset
├── tsconfig.json
├── src/index.tsx          React frontend: orb + chat in the QAM (Phase 0/1)
├── main.py                Decky backend entry (Plugin class, RPC + events)
├── py_modules/rune/        the agent core (pure Python)
│   ├── __init__.py         RuneCore facade (assembles + lifecycle, ADR-008)
│   ├── providers.py        Provider protocol + AnthropicProvider (Claude first)
│   ├── agent.py            pi-style loop: tiny prompt, 4 tools + lazy skills
│   ├── tools.py            read/write/edit/bash + Policy layer (ADR-005)
│   ├── skills.py           lazy skill registry + SteamOS seed catalog
│   └── config.py           settings + 0600 secret store
├── requirements.txt        backend deps (anthropic) — vendor into py_modules
└── docs/                    PLAN / RESEARCH / DECISIONS / ONBOARDING / this
```

## Build — frontend

```bash
pnpm install         # or npm install
pnpm run build       # rollup -> dist/index.js
```

## Build — backend deps

Decky runs the backend as a root service **offline**; it does not `pip install`
at load. Vendor the Anthropic SDK into the plugin so `import anthropic` resolves:

```bash
pip install -r requirements.txt --target py_modules
```

(`py_modules/` is on `sys.path` via `main.py`. The vendored packages are large
model-free pure-Python wheels; they load only when a turn runs.)

## Install to Decky (dev)

Copy the plugin folder into Decky's plugins dir on the device and reload Decky,
or use the Decky CLI. The plugin appears in the Quick Access Menu (🎩 Rune).

```bash
# rough shape — confirm against current Decky docs
rsync -a --delete ./ deck@<handheld>:~/homebrew/plugins/Rune/
```

## First run

1. Open the Rune panel in the QAM.
2. Set a Claude API key — for now via the backend `set_key` callable (the
   phone-pairing onboarding wizard from `ONBOARDING.md` is Phase 1.5, not built
   yet). Temporary path: call `set_key("claude", "<key>")`.
3. Type a message. The orb goes **thinking → speaking**; mutating `bash`/write
   actions raise an on-device **Confirm** prompt (default-deny) before running.

## What's implemented vs stubbed

- **Implemented (unverified):** provider abstraction + Claude streaming/tool loop;
  pi-style agent loop; read/write/edit/bash with the Policy confirm+audit gate;
  lazy skill registry + seed catalog; settings + 0600 secret store; Decky RPC +
  event bridge + worker-thread confirm round-trip; QAM orb + chat frontend;
  Game Mode / Full stop lifecycle hooks (ADR-008).
- **Stubbed / not built:** onboarding wizard + phone-pairing (Phase 1.5); voice
  (Moonshine/Kokoro, Phase 3); the real SteamOS skill procedures (the seed skills
  are one-line shells); auto game-launch detection wiring; providers 2–4
  (Codex/GLM/local); session persistence to disk; the summon overlay (only the
  QAM panel exists so far).

## Next steps

Phase 1: wire `set_key` into a minimal settings row, persist history, and shake
out the Claude loop on-device. Then Phase 1.5 (onboarding), Phase 2 (summon
overlay + Game Mode auto-trigger), Phase 3 (voice). See `docs/PLAN.md` §8.
