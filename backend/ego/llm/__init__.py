from ego.core.config import Settings
from ego.llm.base import LLMError, LLMProvider, LLMResponse, Message, ToolCall, ToolSpec

__all__ = [
    "LLMError",
    "LLMProvider",
    "LLMResponse",
    "Message",
    "ToolCall",
    "ToolSpec",
    "build_provider",
]


def build_provider(settings: Settings) -> LLMProvider:
    """Escolhe o provedor pelo .env. Imports ficam aqui dentro para que só o
    SDK do provedor escolhido precise estar instalado."""
    model = settings.resolved_model
    match settings.llm_provider:
        case "fake":
            from ego.llm.fake import FakeProvider

            return FakeProvider(model=model)
        case "gemini":
            from ego.llm.gemini_provider import GeminiProvider

            return GeminiProvider(
                api_key=settings.gemini_api_key,
                model=model,
                fallback_model=settings.llm_fallback_model or None,
            )
        case "anthropic":
            from ego.llm.anthropic_provider import AnthropicProvider

            return AnthropicProvider(api_key=settings.anthropic_api_key, model=model)
        case "ollama":
            from ego.llm.ollama_provider import OllamaProvider

            return OllamaProvider(base_url=settings.ollama_base_url, model=model)
    raise LLMError(f"Provedor desconhecido: {settings.llm_provider}")
