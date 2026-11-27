from ..config import get_settings
from .base import LLMProvider

_override: LLMProvider | None = None


def set_llm_override(p: LLMProvider | None) -> None:
    """Used by tests to inject a scripted provider."""
    global _override
    _override = p


def get_llm() -> LLMProvider:
    if _override is not None:
        return _override
    s = get_settings()
    kind = s.active_llm
    if kind == "gemini":
        from .gemini import GeminiProvider
        return GeminiProvider(s.gemini_api_key, s.gemini_model)
    if kind == "groq":
        from .groq import GroqProvider
        return GroqProvider(s.groq_api_key, s.groq_model)
    from .simulated import SimulatedProvider
    return SimulatedProvider()


def estimate_cost(input_tokens: int, output_tokens: int) -> float:
    s = get_settings()
    return round(input_tokens / 1e6 * s.llm_price_input_per_m + output_tokens / 1e6 * s.llm_price_output_per_m, 6)
