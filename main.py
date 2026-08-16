"""Rune — Decky Loader backend entry.

Runs as Decky's (root) Python service. Owns the RPC surface the frontend calls
(`callable`) and the events it pushes (`decky.emit`), the agent lifecycle, and
the on-device confirm gate that backs the Policy layer.

The agent runs in a worker thread (the anthropic SDK stream is blocking); text /
thinking / tool events are marshalled back onto Decky's event loop. Nothing is
resident between turns — the provider + its SDK are dropped when a turn ends and
when Game Mode / Full stop fire (ADR-008).

NOTE: unverified in this environment (no python3/Decky here). Build + run on the
device per docs/DEVELOPMENT.md.
"""
from __future__ import annotations

import asyncio
import os
import sys
import threading
import uuid
from typing import Any

# Make the bundled backend package importable regardless of Decky's cwd.
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "py_modules"))

import decky  # provided by Decky Loader at runtime
from rune import RuneCore


class Plugin:
    async def _main(self):
        self._loop = asyncio.get_event_loop()
        self._history: list[dict[str, Any]] = []
        self._pending: dict[str, dict[str, Any]] = {}   # confirm id -> holder
        self._core = RuneCore(confirm=self._confirm_blocking)
        self._worker: threading.Thread | None = None
        decky.logger.info("Rune backend ready")

    async def _unload(self):
        self._core.full_stop()
        decky.logger.info("Rune backend unloaded")

    # --- confirm gate (worker thread <-> frontend) --------------------------
    def _confirm_blocking(self, desc: str) -> bool:
        """Called from the worker thread. Emits a confirm request to the UI and
        blocks until the user answers (default-deny on timeout)."""
        cid = uuid.uuid4().hex
        ev = threading.Event()
        self._pending[cid] = {"event": ev, "allow": False}
        asyncio.run_coroutine_threadsafe(
            decky.emit("rune_confirm", cid, desc), self._loop)
        ev.wait(timeout=120)
        return self._pending.pop(cid, {}).get("allow", False)

    async def confirm_response(self, cid: str, allow: bool):
        holder = self._pending.get(cid)
        if holder:
            holder["allow"] = bool(allow)
            holder["event"].set()

    # --- event marshalling from the worker thread ---------------------------
    def _emit(self, event: str, *args):
        asyncio.run_coroutine_threadsafe(decky.emit(event, *args), self._loop)

    # --- chat ---------------------------------------------------------------
    async def send(self, text: str):
        if self._worker and self._worker.is_alive():
            return {"ok": False, "error": "busy"}

        def work():
            try:
                self._history = self._core.run_turn(
                    text, self._history,
                    on_text=lambda t: self._emit("rune_text", t),
                    on_thinking=lambda t: self._emit("rune_thinking", t),
                    on_tool=lambda name, inp: self._emit("rune_tool", name, inp),
                )
                self._emit("rune_done")
            except Exception as exc:  # surface to UI, don't die
                self._emit("rune_error", f"{type(exc).__name__}: {exc}")

        self._worker = threading.Thread(target=work, daemon=True)
        self._worker.start()
        return {"ok": True}

    async def stop(self):
        self._core.cancel()
        return {"ok": True}

    # --- lifecycle (Game Mode / Full stop, ADR-008) -------------------------
    async def game_mode(self):
        self._core.game_mode()
        return {"ok": True}

    async def full_stop(self):
        self._core.full_stop()
        return {"ok": True}

    # --- config -------------------------------------------------------------
    async def set_key(self, provider: str, key: str):
        self._core.set_key(provider, key)
        return {"ok": True}

    async def set_provider(self, provider: str, model: str | None = None):
        self._core.set_provider(provider, model)
        return {"ok": True}

    async def get_status(self):
        return self._core.status()

    async def clear_history(self):
        self._history = []
        return {"ok": True}
