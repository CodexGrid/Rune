"""Lazy skills (pi's model): each skill contributes a single one-line entry to
the system prompt; the full instructions load only when the agent calls
`load_skill(name)`. This keeps context — and therefore latency and cost — tiny
on the handheld.

Skills are markdown files on disk (`<skills_dir>/<name>.md`) whose first line is
the one-line description. A seed set of SteamOS-shaped skills is written on first
run; the agent can author more (write a new `.md`), which is pi's
"extend-yourself" idea, itself gated by the Policy layer.
"""
from __future__ import annotations

from pathlib import Path

# Seed catalog. Kept intentionally short; the point is the *shape*. Real
# procedures get filled in as each is implemented and tested on-device.
_SEED: dict[str, str] = {
    "setup-emulators": (
        "Set up game emulators end-to-end (never drop to Desktop Mode).\n\n"
        "Drive EmuDeck's non-interactive installer and Steam ROM Manager from "
        "here; add the emulated titles as non-Steam shortcuts with art. Preview "
        "what will be installed, confirm on-device, then run. Summarize what was "
        "added. See docs/PLAN.md §4."
    ),
    "set-tdp": (
        "Adjust TDP / power on the Legion Go 2.\n\n"
        "Prefer steamos-manager / hhd over raw sysfs. Show the current and target "
        "values, confirm, apply. Warn that aggressive TDP affects battery/thermals."
    ),
    "add-nonsteam-shortcut": (
        "Register an app or emulated title into the Steam library.\n\n"
        "Add a non-Steam shortcut and (optionally) fetch art via Steam ROM "
        "Manager. Confirm the target before writing shortcuts.vdf."
    ),
    "update-system": (
        "Check for and apply SteamOS updates safely.\n\n"
        "Report the pending update, warn before any reboot, and never leave the "
        "rootfs writable. Prefer the supported update path over manual rootfs edits."
    ),
    "web-research": (
        "Search the web, fetch pages, and summarize with citations.\n\n"
        "Use the configured search + fetch path; cite sources back in the reply "
        "so the user can see where an answer came from. See docs/PLAN.md §6."
    ),
    "diagnose": (
        "Read logs / status and explain what is wrong in plain language.\n\n"
        "Use read-only bash (journalctl, systemctl status, dmesg) — no mutations "
        "— then explain and, if a fix exists, propose it for confirmation."
    ),
}


class SkillRegistry:
    def __init__(self, skills_dir: Path):
        self.dir = skills_dir
        self.dir.mkdir(parents=True, exist_ok=True)
        self._seed()

    def _seed(self) -> None:
        for name, body in _SEED.items():
            path = self.dir / f"{name}.md"
            if not path.exists():
                path.write_text(body)

    def index(self) -> list[tuple[str, str]]:
        """(name, one-line description) for every skill on disk."""
        out = []
        for path in sorted(self.dir.glob("*.md")):
            first = path.read_text().splitlines()[0].strip() if path.stat().st_size else ""
            out.append((path.stem, first))
        return out

    def load(self, name: str) -> str | None:
        path = self.dir / f"{name}.md"
        return path.read_text() if path.exists() else None
