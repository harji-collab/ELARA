import json

import httpx

from ..config import get_settings
from .base import LLMError, LLMResponse, ToolCall

URL = "https://api.groq.com/openai/v1"


class GroqProvider:
    """OpenAI-compatible chat-completions provider. Works for Groq and, by changing URL, similar APIs."""
    name = "groq"
    simulated = False

    def __init__(self, api_key: str, model: str):
        self.api_key = api_key
        self.model = model

    def generate(self, system: str, messages: list[dict], tools: list[dict], context: dict) -> LLMResponse:
        msgs: list[dict] = [{"role": "system", "content": system}]
        for m in messages:
            if m["role"] == "user":
                msgs.append({"role": "user", "content": m["content"]})
            elif m["role"] == "assistant":
                am: dict = {"role": "assistant", "content": m.get("content") or ""}
                if m.get("tool_calls"):
                    am["tool_calls"] = [{"id": c.id, "type": "function",
                                         "function": {"name": c.name, "arguments": json.dumps(c.args)}} for c in m["tool_calls"]]
                msgs.append(am)
            else:
                msgs.append({"role": "tool", "tool_call_id": m["tool_call_id"], "content": json.dumps(m["content"], default=str)})
        body: dict = {"model": self.model, "messages": msgs, "temperature": 0.3, "max_tokens": 1024}
        if tools:
            body["tools"] = [{"type": "function", "function": t} for t in tools]
        try:
            r = httpx.post(f"{URL}/chat/completions", json=body, headers={"Authorization": f"Bearer {self.api_key}"},
                           timeout=get_settings().llm_timeout_seconds)
        except httpx.HTTPError as e:
            raise LLMError(f"Groq request failed: {type(e).__name__}", retryable=True) from e
        if r.status_code != 200:
            retryable = r.status_code in (408, 425, 429) or r.status_code >= 500
            raise LLMError(f"Groq HTTP {r.status_code}: {r.text[:300]}", retryable=retryable)
        data = r.json()
        msg = data["choices"][0]["message"]
        calls = []
        for c in msg.get("tool_calls") or []:
            try:
                args = json.loads(c["function"].get("arguments") or "{}")
            except json.JSONDecodeError:
                args = {}
            calls.append(ToolCall(c["id"], c["function"]["name"], args))
        u = data.get("usage") or {}
        return LLMResponse((msg.get("content") or "").strip(), calls, u.get("prompt_tokens", 0), u.get("completion_tokens", 0))

    def ping(self) -> tuple[bool, str]:
        try:
            r = httpx.get(f"{URL}/models", headers={"Authorization": f"Bearer {self.api_key}"}, timeout=10)
            return (True, "ok") if r.status_code == 200 else (False, f"HTTP {r.status_code}")
        except httpx.HTTPError as e:
            return False, type(e).__name__
