import uuid

import httpx

from ..config import get_settings
from .base import LLMError, LLMResponse, ToolCall

BASE = "https://generativelanguage.googleapis.com/v1beta"


class GeminiProvider:
    name = "gemini"
    simulated = False

    def __init__(self, api_key: str, model: str):
        self.api_key = api_key
        self.model = model

    def _contents(self, messages: list[dict]) -> list[dict]:
        out: list[dict] = []
        for m in messages:
            if m["role"] == "user":
                out.append({"role": "user", "parts": [{"text": m["content"]}]})
            elif m["role"] == "assistant":
                if m.get("raw"):  # replay original parts so thought signatures survive
                    out.append({"role": "model", "parts": m["raw"]})
                    continue
                parts = [{"text": m["content"]}] if m.get("content") else []
                parts += [{"functionCall": {"name": c.name, "args": c.args}} for c in m.get("tool_calls", [])]
                out.append({"role": "model", "parts": parts})
            elif m["role"] == "tool":
                part = {"functionResponse": {"name": m["name"], "response": m["content"]}}
                if out and out[-1]["role"] == "user" and "functionResponse" in out[-1]["parts"][0]:
                    out[-1]["parts"].append(part)  # parallel tool results belong in one turn
                else:
                    out.append({"role": "user", "parts": [part]})
        return out

    def generate(self, system: str, messages: list[dict], tools: list[dict], context: dict) -> LLMResponse:
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": self._contents(messages),
            "generationConfig": {"temperature": 0.3, "maxOutputTokens": 1024},
        }
        if tools:
            body["tools"] = [{"functionDeclarations": tools}]
        try:
            r = httpx.post(f"{BASE}/models/{self.model}:generateContent", json=body,
                           headers={"x-goog-api-key": self.api_key}, timeout=get_settings().llm_timeout_seconds)
        except httpx.HTTPError as e:
            raise LLMError(f"Gemini request failed: {type(e).__name__}", retryable=True) from e
        if r.status_code != 200:
            retryable = r.status_code in (408, 425, 429) or r.status_code >= 500
            raise LLMError(f"Gemini HTTP {r.status_code}: {r.text[:300]}", retryable=retryable)
        data = r.json()
        cands = data.get("candidates") or []
        if not cands:
            raise LLMError(f"Gemini returned no candidates: {str(data.get('promptFeedback'))[:200]}")
        parts = (cands[0].get("content") or {}).get("parts") or []
        text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
        calls = [ToolCall(uuid.uuid4().hex[:12], p["functionCall"]["name"], dict(p["functionCall"].get("args") or {}))
                 for p in parts if "functionCall" in p]
        usage = data.get("usageMetadata") or {}
        return LLMResponse(text.strip(), calls, usage.get("promptTokenCount", 0),
                           usage.get("candidatesTokenCount", 0) + usage.get("thoughtsTokenCount", 0), raw=parts)

    def ping(self) -> tuple[bool, str]:
        try:
            r = httpx.get(f"{BASE}/models/{self.model}", headers={"x-goog-api-key": self.api_key}, timeout=10)
            return (True, "ok") if r.status_code == 200 else (False, f"HTTP {r.status_code}: {r.text[:160]}")
        except httpx.HTTPError as e:
            return False, type(e).__name__
