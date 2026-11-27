"""Provider-neutral LLM interface. Add a provider by implementing LLMProvider and registering it in factory.py."""
from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class ToolCall:
    id: str
    name: str
    args: dict


@dataclass
class LLMResponse:
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    raw: Any = None  # provider-specific payload replayed on the next turn (e.g. Gemini thought signatures)


class LLMError(Exception):
    def __init__(self, message: str, *, retryable: bool = False):
        super().__init__(message)
        self.retryable = retryable


class LLMProvider(Protocol):
    name: str
    model: str
    simulated: bool

    def generate(self, system: str, messages: list[dict], tools: list[dict], context: dict) -> LLMResponse:
        """messages: {"role": "user"|"assistant"|"tool", "content": ..., "tool_calls": [ToolCall], "name": str, "raw": Any}
        tools: {"name", "description", "parameters": JSON-schema}
        context: structured hints (language, conversation state). Real providers may ignore it."""
        ...
