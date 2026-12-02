"""Selects the LLM provider from settings.

Imports are lazy so that running with ``LLM_PROVIDER=echo`` never touches a
vendor SDK — the offline path stays genuinely dependency-free.

``deepseek``, ``openai`` and ``openai_compatible`` use the LangChain text
adapter (they differ only in their default base URL). The
existing compatible endpoint adapter handles image extraction.
"""

from __future__ import annotations

from app.core.config import Settings
from app.application.ports.llm import LLMProvider
from app.infrastructure.ai.echo_provider import EchoProvider

__all__ = ["create_llm_provider"]

from app.core.config import OPENAI_COMPATIBLE_PROVIDERS

_OPENAI_COMPATIBLE = OPENAI_COMPATIBLE_PROVIDERS


def create_llm_provider(settings: Settings) -> LLMProvider:
    if settings.llm_provider == "anthropic":
        from app.infrastructure.ai.anthropic_provider import AnthropicProvider

        return AnthropicProvider(settings)

    if settings.llm_provider in _OPENAI_COMPATIBLE:
        from app.infrastructure.ai.langchain_provider import LangChainProvider

        return LangChainProvider(settings)

    return EchoProvider()
