from flask import current_app

from .base import AIProvider, AIProviderError


def get_provider() -> AIProvider:
    """Provider factory. Add new providers here; everything else depends only on AIProvider."""
    cfg = current_app.config
    name = (cfg.get("AI_PROVIDER") or "gemini").lower()
    if name == "fake":
        from .fake import FakeProvider
        return FakeProvider.instance()
    if name == "gemini":
        from .gemini import GeminiProvider
        return GeminiProvider(cfg.get("AI_API_KEY", ""), cfg.get("AI_MODEL", "gemini-3.5-flash-lite"))
    if name == "anthropic":
        from .anthropic import AnthropicProvider
        return AnthropicProvider(cfg.get("AI_API_KEY", ""), cfg.get("AI_MODEL", ""))
    raise AIProviderError(f"Unknown AI provider '{name}'")
