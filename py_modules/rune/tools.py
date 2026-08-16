"""The four primitive tools (read/write/edit/bash) plus the Policy layer that
gates every system mutation (ADR-005).

pi's philosophy: a tiny fixed tool set, with breadth coming from `bash` and from
lazily-loaded skills — not a bus of always-resident tools. But `bash` here is
NOT raw root: destructive / system-touching commands are classified and routed
through a confirm gate, every mutation is audited, and file writes are scoped to
$HOME by default.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from .providers import ToolSpec


@dataclass
class ToolResult:
    content: str
    is_error: bool = False


# A confirm gate: given a human-readable description of a pending mutation,
# return True to allow. The Decky backend wires this to an on-device prompt
# (dry-run preview -> confirm). Default-deny keeps the agent safe headless.
ConfirmGate = Callable[[str], bool]


def _deny(_desc: str) -> bool:
    return False


# Commands that never need confirmation — read-only inspection.
_SAFE_BASH = re.compile(
    r"^\s*(ls|cat|echo|pwd|whoami|id|uname|df|free|ps|grep|find|head|tail|"
    r"which|stat|env|printenv|date|uptime|systemctl\s+status|journalctl|"
    r"flatpak\s+list|nvidia-smi|glxinfo|lscpu|lsblk)\b"
)

# Commands that always require confirmation — mutate the system.
_MUTATING_BASH = re.compile(
    r"\b(rm|mv|dd|mkfs|steamos-readonly|pacman|sudo|systemctl\s+(start|stop|"
    r"restart|enable|disable)|flatpak\s+(install|uninstall)|reboot|shutdown|"
    r"chmod|chown|tee|>>?|EmuDeck)\b"
)


class Policy:
    """Classifies actions and enforces the confirm/audit contract."""

    def __init__(self, home: Path, audit_path: Path, confirm: ConfirmGate = _deny):
        self.home = home
        self.audit_path = audit_path
        self.confirm = confirm

    def _audit(self, action: str, detail: str, outcome: str) -> None:
        self.audit_path.parent.mkdir(parents=True, exist_ok=True)
        rec = {"ts": time.time(), "action": action, "detail": detail,
               "outcome": outcome}
        with self.audit_path.open("a") as fh:
            fh.write(json.dumps(rec) + "\n")

    def resolve_in_home(self, path: str) -> Path:
        """Resolve `path`, refusing anything outside $HOME (writes only)."""
        p = (self.home / path).resolve() if not os.path.isabs(path) else Path(path).resolve()
        if self.home not in p.parents and p != self.home:
            raise PermissionError(f"write outside $HOME is not allowed: {p}")
        return p

    def classify_bash(self, command: str) -> str:
        if _MUTATING_BASH.search(command):
            return "mutating"
        if _SAFE_BASH.match(command):
            return "safe"
        return "unknown"  # treated as needing confirmation, conservatively

    def gate_bash(self, command: str) -> bool:
        kind = self.classify_bash(command)
        if kind == "safe":
            return True
        allowed = self.confirm(f"Run command: {command}")
        self._audit("bash", command, "allowed" if allowed else "denied")
        return allowed


class ToolExecutor:
    """Executes the four primitives, enforcing Policy. `skills` is the lazy
    skill registry (see skills.py) so `load_skill` can inject full instructions
    on demand.
    """

    def __init__(self, policy: Policy, skills):
        self.policy = policy
        self.skills = skills

    # --- tool schemas exposed to the model ---------------------------------
    def specs(self) -> list[ToolSpec]:
        return [
            ToolSpec("read", "Read a text file from disk.",
                     {"type": "object",
                      "properties": {"path": {"type": "string"}},
                      "required": ["path"]}),
            ToolSpec("write", "Write (overwrite) a text file under $HOME.",
                     {"type": "object",
                      "properties": {"path": {"type": "string"},
                                     "content": {"type": "string"}},
                      "required": ["path", "content"]}),
            ToolSpec("edit", "Replace an exact substring in a file under $HOME.",
                     {"type": "object",
                      "properties": {"path": {"type": "string"},
                                     "old": {"type": "string"},
                                     "new": {"type": "string"}},
                      "required": ["path", "old", "new"]}),
            ToolSpec("bash", "Run a shell command. Mutating/system commands are "
                             "confirmed on-device before running.",
                     {"type": "object",
                      "properties": {"command": {"type": "string"}},
                      "required": ["command"]}),
            ToolSpec("load_skill", "Load the full instructions for a named skill "
                                   "(SteamOS operations). Call by name from the "
                                   "skill index in the system prompt.",
                     {"type": "object",
                      "properties": {"name": {"type": "string"}},
                      "required": ["name"]}),
        ]

    # --- dispatch -----------------------------------------------------------
    def execute(self, name: str, args: dict[str, Any]) -> ToolResult:
        try:
            handler = getattr(self, f"_tool_{name}", None)
            if handler is None:
                return ToolResult(f"unknown tool: {name}", is_error=True)
            return handler(args)
        except Exception as exc:  # surface, don't crash the loop
            return ToolResult(f"{type(exc).__name__}: {exc}", is_error=True)

    def _tool_read(self, args) -> ToolResult:
        p = Path(os.path.expanduser(args["path"]))
        return ToolResult(p.read_text())

    def _tool_write(self, args) -> ToolResult:
        p = self.policy.resolve_in_home(args["path"])
        if not self.policy.confirm(f"Write {len(args['content'])} bytes to {p}"):
            self.policy._audit("write", str(p), "denied")
            return ToolResult(f"write to {p} was declined on-device", is_error=True)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(args["content"])
        self.policy._audit("write", str(p), "allowed")
        return ToolResult(f"wrote {p}")

    def _tool_edit(self, args) -> ToolResult:
        p = self.policy.resolve_in_home(args["path"])
        text = p.read_text()
        if args["old"] not in text:
            return ToolResult("old string not found (or not unique)", is_error=True)
        if not self.policy.confirm(f"Edit {p}"):
            return ToolResult(f"edit to {p} was declined on-device", is_error=True)
        p.write_text(text.replace(args["old"], args["new"], 1))
        self.policy._audit("edit", str(p), "allowed")
        return ToolResult(f"edited {p}")

    def _tool_bash(self, args) -> ToolResult:
        cmd = args["command"]
        if not self.policy.gate_bash(cmd):
            return ToolResult(f"command declined on-device: {cmd}", is_error=True)
        proc = subprocess.run(cmd, shell=True, capture_output=True, text=True,
                              timeout=120)
        out = (proc.stdout or "") + (proc.stderr or "")
        return ToolResult(out.strip() or f"(exit {proc.returncode})",
                          is_error=proc.returncode != 0)

    def _tool_load_skill(self, args) -> ToolResult:
        body = self.skills.load(args["name"])
        if body is None:
            return ToolResult(f"no such skill: {args['name']}", is_error=True)
        return ToolResult(body)
