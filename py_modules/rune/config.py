"""Config + secrets. Keys live backend-only at 0600 and never touch the
frontend (ADR-005/006). Paths follow XDG under the user's home.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, asdict
from pathlib import Path

APP = "rune"


def _home() -> Path:
    return Path(os.path.expanduser("~"))


def _state_dir() -> Path:
    base = os.environ.get("XDG_DATA_HOME") or (_home() / ".local" / "share")
    d = Path(base) / APP
    d.mkdir(parents=True, exist_ok=True)
    return d


@dataclass
class Settings:
    provider: str = "claude"            # claude | codex | glm | local
    model: str = "claude-opus-4-8"
    # Auto game-mode default is "dormant" (instant re-summon), per the user's
    # ADR-008 choice; Full stop stays a manual action.
    auto_game_mode: bool = True
    voice_enabled: bool = False


class Store:
    """Tiny JSON settings store + 0600 secret file. No external deps."""

    def __init__(self, state_dir: Path | None = None):
        self.dir = state_dir or _state_dir()
        self.settings_path = self.dir / "settings.json"
        self.secret_path = self.dir / "secrets.json"
        self.audit_path = self.dir / "audit.log"
        self.skills_dir = self.dir / "skills"
        self.home = _home()

    # --- settings ---
    def load_settings(self) -> Settings:
        if self.settings_path.exists():
            data = json.loads(self.settings_path.read_text())
            return Settings(**{**asdict(Settings()), **data})
        return Settings()

    def save_settings(self, settings: Settings) -> None:
        self.settings_path.write_text(json.dumps(asdict(settings), indent=2))

    # --- secrets (0600, backend-only) ---
    def _read_secrets(self) -> dict[str, str]:
        if not self.secret_path.exists():
            return {}
        return json.loads(self.secret_path.read_text())

    def set_key(self, provider: str, key: str) -> None:
        secrets = self._read_secrets()
        secrets[provider] = key
        self.secret_path.write_text(json.dumps(secrets))
        os.chmod(self.secret_path, 0o600)

    def get_key(self, provider: str) -> str | None:
        return self._read_secrets().get(provider)

    def has_key(self, provider: str) -> bool:
        return bool(self.get_key(provider))
