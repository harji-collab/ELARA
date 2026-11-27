"""The real LLM providers cannot be called without keys, so their request/response mapping is checked against
recorded-shape payloads. This verifies our code, not Google's or Groq's service."""
import json

import httpx
import pytest

from app.agent.tools import REGISTRY, _clean_schema
from app.llm.base import LLMError, ToolCall
from app.llm.gemini import GeminiProvider
from app.llm.groq import GroqProvider

HISTORY = [
    {"role": "user", "content": "2 BHK in Velachery?"},
    {"role": "assistant", "content": "", "tool_calls": [ToolCall("c1", "search_properties", {"bhk": 2}), ToolCall("c2", "create_lead", {"bhk": 2})],
     "raw": [{"functionCall": {"name": "search_properties", "args": {"bhk": 2}}, "thoughtSignature": "sig-abc"}, {"functionCall": {"name": "create_lead", "args": {"bhk": 2}}}]},
    {"role": "tool", "name": "search_properties", "tool_call_id": "c1", "content": {"count": 1}},
    {"role": "tool", "name": "create_lead", "tool_call_id": "c2", "content": {"status": "new"}},
]
TOOLS = [{"name": "search_properties", "description": "d", "parameters": {"type": "object", "properties": {"bhk": {"type": "integer"}}}}]


def test_gemini_request_and_response_mapping(monkeypatch):
    seen = {}

    def fake_post(url, json=None, headers=None, timeout=None):
        seen.update(url=url, body=json, headers=headers)
        return httpx.Response(200, json={"candidates": [{"content": {"role": "model", "parts": [
            {"text": "internal reasoning", "thought": True}, {"text": "Velachery la 1 property irukku."},
            {"functionCall": {"name": "get_property_details", "args": {"property_code": "P-1001"}}, "thoughtSignature": "sig-xyz"}]}}],
            "usageMetadata": {"promptTokenCount": 120, "candidatesTokenCount": 30, "thoughtsTokenCount": 10}})

    monkeypatch.setattr(httpx, "post", fake_post)
    resp = GeminiProvider("KEY", "gemini-test").generate("SYSTEM", HISTORY, TOOLS, {})
    assert seen["url"].endswith("/models/gemini-test:generateContent") and seen["headers"]["x-goog-api-key"] == "KEY"
    assert "KEY" not in seen["url"]                                               # key travels in a header, never the URL
    body = seen["body"]
    assert body["systemInstruction"]["parts"][0]["text"] == "SYSTEM" and body["tools"][0]["functionDeclarations"] == TOOLS
    roles = [c["role"] for c in body["contents"]]
    assert roles == ["user", "model", "user"]                                     # both tool results merged into one turn
    assert body["contents"][1]["parts"][0]["thoughtSignature"] == "sig-abc"       # thought signature replayed verbatim
    assert [p["functionResponse"]["name"] for p in body["contents"][2]["parts"]] == ["search_properties", "create_lead"]
    assert resp.text == "Velachery la 1 property irukku."                         # thought parts are not shown to customers
    assert resp.tool_calls[0].name == "get_property_details" and resp.tool_calls[0].args == {"property_code": "P-1001"}
    assert (resp.input_tokens, resp.output_tokens) == (120, 40)


def test_gemini_http_error_is_reported_without_simulated_fallback(monkeypatch):
    def fake_post(url, json=None, headers=None, timeout=None):
        return httpx.Response(404, json={"error": {"code": 404, "message": "model unavailable"}})

    monkeypatch.setattr(httpx, "post", fake_post)
    with pytest.raises(LLMError, match="Gemini HTTP 404:.*model unavailable") as caught:
        GeminiProvider("KEY", "retired-model").generate("SYSTEM", HISTORY[:1], [], {})
    assert caught.value.retryable is False


def test_gemini_service_unavailable_is_marked_retryable(monkeypatch):
    monkeypatch.setattr(httpx, "post", lambda *a, **kw: httpx.Response(503, json={"error": {"message": "busy"}}))
    with pytest.raises(LLMError, match="Gemini HTTP 503") as caught:
        GeminiProvider("KEY", "current-model").generate("SYSTEM", HISTORY[:1], [], {})
    assert caught.value.retryable is True


def test_groq_request_and_response_mapping(monkeypatch):
    seen = {}

    def fake_post(url, json=None, headers=None, timeout=None):
        seen.update(body=json, headers=headers)
        return httpx.Response(200, json={"choices": [{"message": {"content": None, "tool_calls": [
            {"id": "call_9", "type": "function", "function": {"name": "check_availability", "arguments": "{\"date\": \"2026-12-01\"}"}}]}}],
            "usage": {"prompt_tokens": 50, "completion_tokens": 9}})

    monkeypatch.setattr(httpx, "post", fake_post)
    resp = GroqProvider("KEY", "m").generate("SYSTEM", HISTORY, TOOLS, {})
    msgs = seen["body"]["messages"]
    assert [m["role"] for m in msgs] == ["system", "user", "assistant", "tool", "tool"]
    assert msgs[2]["tool_calls"][0]["function"]["arguments"] == json.dumps({"bhk": 2}) and msgs[3]["tool_call_id"] == "c1"
    assert resp.tool_calls[0].args == {"date": "2026-12-01"} and resp.text == ""


def test_tool_schemas_are_plain_function_declarations():
    for d in REGISTRY.values():
        schema = _clean_schema(d.input_model.model_json_schema())
        assert schema["type"] == "object"
        for name, prop in schema["properties"].items():
            assert prop.get("type") in ("string", "number", "integer", "boolean"), (d.name, name, prop)
            assert "anyOf" not in prop and "$ref" not in prop
        assert "tenant_id" not in schema["properties"]                            # the model can never choose a tenant
