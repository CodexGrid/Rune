"""The pi-style agent core: a sub-1k-token system prompt, four primitive tools
plus lazy skills, and a manual tool-use loop over a Provider.

The loop is deliberately small — breadth comes from `bash` and skills, not from
a large resident tool set (pi's philosophy). All mutation safety lives in the
Policy layer (ADR-005), not here.
"""
from __future__ import annotations

from typing import Any, Callable

from .providers import Provider, Turn
from .skills import SkillRegistry
from .tools import ToolExecutor

# Kept intentionally short. The one-line skill index is appended at runtime.
_BASE_PROMPT = """You are Rune, a handheld agent living inside SteamOS Big Picture on a Lenovo Legion Go 2.

You help by talking and by doing: answer questions, and operate the system when asked (emulators, power/TDP, shortcuts, updates, research).

Tools: read, write, edit, bash, load_skill. Prefer the simplest that works. `bash` mutating/system commands are confirmed on-device before they run — that is expected; propose the command and let the gate handle approval. File writes are scoped to the user's home.

Skills below are one line each; call load_skill(name) to get full instructions only when a task needs them. If a needed skill does not exist, you may write a new one (a markdown file under the skills dir) rather than hard-coding steps.

Be concise — you are read on a small screen. Lead with the outcome. Never claim a change was made unless a tool result confirms it."""


# Callbacks the Decky backend wires to pushed frontend events.
OnText = Callable[[str], None]
OnThinking = Callable[[str], None]
OnTool = Callable[[str, dict[str, Any]], None]


class Agent:
    def __init__(self, provider: Provider, executor: ToolExecutor,
                 skills: SkillRegistry, max_steps: int = 12):
        self.provider = provider
        self.executor = executor
        self.skills = skills
        self.max_steps = max_steps
        self._cancel = False

    def cancel(self) -> None:
        self._cancel = True

    def _system(self) -> str:
        index = "\n".join(f"- {name}: {desc}"
                          for name, desc in self.skills.index())
        return f"{_BASE_PROMPT}\n\nSkills:\n{index}"

    def run(self, user_text: str, history: list[dict[str, Any]],
            on_text: OnText | None = None, on_thinking: OnThinking | None = None,
            on_tool: OnTool | None = None) -> list[dict[str, Any]]:
        """Run one user turn to completion. Returns the updated message list
        (append to conversation history)."""
        self._cancel = False
        messages = list(history) + [{"role": "user", "content": user_text}]
        system = self._system()
        specs = self.executor.specs()

        for _ in range(self.max_steps):
            if self._cancel:
                break
            turn: Turn = self.provider.stream_turn(
                system=system, messages=messages, tools=specs,
                on_text=on_text, on_thinking=on_thinking)

            # Preserve the assistant content verbatim (thinking blocks included).
            messages.append({"role": "assistant", "content": turn.raw_content})

            if not turn.tool_calls:
                break

            results = []
            for call in turn.tool_calls:
                if on_tool:
                    on_tool(call.name, call.input)
                out = self.executor.execute(call.name, call.input)
                results.append({
                    "type": "tool_result",
                    "tool_use_id": call.id,
                    "content": out.content,
                    "is_error": out.is_error,
                })
            messages.append({"role": "user", "content": results})

        return messages
