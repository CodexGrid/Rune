"""Provider abstraction — normalizes chat + streaming + tool-calling across
back-ends. Claude (Anthropic) is primary and the schema we normalize against;
Codex/GPT, GLM, and a local model are future implementations of the same
`Provider` protocol (ADR-003).

Providers are loaded lazily (only when the agent actually runs a turn), so the
idle footprint stays at zero per ADR-008 — importing this module does not import
any vendor SDK until a provider is instantiated.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Protocol, runtime_checkable


# --- Normalized types -------------------------------------------------------

@dataclass
class ToolSpec:
    """A tool exposed to the model, in provider-neutral form."""
    name: str
    description: str
    input_schema: dict[str, Any]


@dataclass
class ToolCall:
    id: str
    name: str
    input: dict[str, Any]


@dataclass
class Turn:
    """The result of a single provider turn."""
    text: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    stop_reason: str = "end_turn"
    usage: dict[str, int] = field(default_factory=dict)
    # The assistant content exactly as the provider returned it. It MUST be
    # appended to the running message list verbatim before the tool results —
    # for Claude this preserves thinking blocks, which the API rejects if
    # modified on replay (same-model turns).
    raw_content: Any = None


# Streaming callbacks. Any may be None.
OnText = Callable[[str], None]
OnThinking = Callable[[str], None]


@runtime_checkable
class Provider(Protocol):
    name: str
    model: str

    def stream_turn(
        self,
        *,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[ToolSpec],
        on_text: OnText | None = None,
        on_thinking: OnThinking | None = None,
    ) -> Turn:
        ...


# --- Claude (Anthropic) — primary -------------------------------------------

# Default model per the claude-api skill: most capable, user-switchable in
# settings. The whole point of Rune is brain-agnostic, so the model is config.
DEFAULT_ANTHROPIC_MODEL = "claude-opus-4-8"


class AnthropicProvider:
    """Claude via the official `anthropic` SDK, native Messages API + tool_use.

    Uses adaptive thinking (the only supported mode on Opus 4.8) and streaming
    so large/long turns never hit the SDK's non-streaming timeout guard.
    """

    name = "claude"

    def __init__(self, api_key: str, model: str = DEFAULT_ANTHROPIC_MODEL,
                 max_tokens: int = 8000):
        # Imported here, not at module top, to keep idle imports vendor-free.
        import anthropic

        self._anthropic = anthropic
        self._client = anthropic.Anthropic(api_key=api_key)
        self.model = model
        self.max_tokens = max_tokens

    def stream_turn(self, *, system, messages, tools, on_text=None,
                    on_thinking=None) -> Turn:
        tool_params = [
            {"name": t.name, "description": t.description,
             "input_schema": t.input_schema}
            for t in tools
        ]

        with self._client.messages.stream(
            model=self.model,
            max_tokens=self.max_tokens,
            system=system,
            messages=messages,
            tools=tool_params or self._anthropic.NOT_GIVEN,
            thinking={"type": "adaptive"},
        ) as stream:
            for event in stream:
                if event.type == "content_block_delta":
                    delta = event.delta
                    if delta.type == "text_delta" and on_text:
                        on_text(delta.text)
                    elif delta.type == "thinking_delta" and on_thinking:
                        on_thinking(delta.thinking)
            final = stream.get_final_message()

        tool_calls = [
            ToolCall(id=b.id, name=b.name, input=dict(b.input))
            for b in final.content if b.type == "tool_use"
        ]
        text = "".join(b.text for b in final.content if b.type == "text")
        usage = {
            "input_tokens": getattr(final.usage, "input_tokens", 0),
            "output_tokens": getattr(final.usage, "output_tokens", 0),
        }
        return Turn(
            text=text,
            tool_calls=tool_calls,
            stop_reason=final.stop_reason or "end_turn",
            usage=usage,
            raw_content=final.content,
        )
