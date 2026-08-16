"""Rune backend core — assembles the pieces and exposes a small facade the
Decky `main.py` drives. Nothing heavy is imported or instantiated until a turn
actually runs (ADR-008): the provider (and its vendor SDK) is built on demand
and dropped when idle.
"""
from __future__ import annotations

from typing import Any, Callable

from .agent import Agent
from .config import Settings, Store
from .providers import AnthropicProvider, Provider
from .skills import SkillRegistry
from .tools import Policy, ToolExecutor

__all__ = ["RuneCore", "Settings"]


class RuneCore:
    """Owns config + lifecycle; builds an Agent per turn.

    `confirm` is the on-device confirm gate (dry-run -> confirm). The Decky
    backend supplies one that round-trips to the frontend; headless it stays
    default-deny so nothing mutates without approval.
    """

    def __init__(self, store: Store | None = None,
                 confirm: Callable[[str], bool] | None = None):
        self.store = store or Store()
        self.settings = self.store.load_settings()
        self.skills = SkillRegistry(self.store.skills_dir)
        self._confirm = confirm or (lambda _desc: False)
        self._agent: Agent | None = None       # built lazily per summon
        self.stopped = False                    # Full stop / Game Mode flag

    # --- lifecycle (ADR-008) ------------------------------------------------
    def set_confirm(self, confirm: Callable[[str], bool]) -> None:
        self._confirm = confirm

    def game_mode(self) -> None:
        """Dormant: drop the agent + provider so nothing is resident. The
        interpreter stays alive for instant re-summon (the chosen default)."""
        if self._agent:
            self._agent.cancel()
        self._agent = None

    def full_stop(self) -> None:
        """Literal-zero request. The backend process should exit after this;
        Decky re-arms it on next summon."""
        self.game_mode()
        self.stopped = True

    # --- provider / agent (built on demand) ---------------------------------
    def _build_provider(self) -> Provider:
        prov = self.settings.provider
        if prov == "claude":
            key = self.store.get_key("claude")
            if not key:
                raise RuntimeError("no Claude API key configured")
            return AnthropicProvider(api_key=key, model=self.settings.model)
        # codex / glm / local land here in Phase 6.
        raise NotImplementedError(f"provider not yet implemented: {prov}")

    def _build_agent(self) -> Agent:
        policy = Policy(home=self.store.home, audit_path=self.store.audit_path,
                        confirm=self._confirm)
        executor = ToolExecutor(policy=policy, skills=self.skills)
        return Agent(self._build_provider(), executor, self.skills)

    # --- run a turn ---------------------------------------------------------
    def run_turn(self, user_text: str, history: list[dict[str, Any]],
                 on_text=None, on_thinking=None, on_tool=None
                 ) -> list[dict[str, Any]]:
        self.stopped = False
        self._agent = self._build_agent()
        try:
            return self._agent.run(user_text, history, on_text=on_text,
                                   on_thinking=on_thinking, on_tool=on_tool)
        finally:
            self._agent = None  # drop provider/SDK refs -> idle footprint zero

    def cancel(self) -> None:
        if self._agent:
            self._agent.cancel()

    # --- settings passthroughs ----------------------------------------------
    def set_provider(self, provider: str, model: str | None = None) -> None:
        self.settings.provider = provider
        if model:
            self.settings.model = model
        self.store.save_settings(self.settings)

    def set_key(self, provider: str, key: str) -> None:
        self.store.set_key(provider, key)

    def status(self) -> dict[str, Any]:
        return {
            "provider": self.settings.provider,
            "model": self.settings.model,
            "has_key": self.store.has_key(self.settings.provider),
            "voice_enabled": self.settings.voice_enabled,
            "auto_game_mode": self.settings.auto_game_mode,
            "skills": [name for name, _ in self.skills.index()],
        }
