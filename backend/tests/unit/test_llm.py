import asyncio

import httpx

from app.config import Settings
from app.llm import LlmService, MistralLlmProvider


def mistral_settings() -> Settings:
    return Settings(llm_provider="mistral", mistral_api_key="test-key", mistral_model="mistral-test")


def test_mistral_provider_with_mock_transport() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"] == "Bearer test-key"
        assert request.url.path.endswith("/chat/completions")
        return httpx.Response(200, json={"choices": [{"message": {"content": "Réponse Mistral simulée"}}]})

    provider = MistralLlmProvider(mistral_settings(), transport=httpx.MockTransport(handler))
    result = asyncio.run(provider.generate("Système", "Bonjour"))
    assert result.text == "Réponse Mistral simulée"
    assert result.provider == "mistral"


def test_mistral_provider_retries_transient_http_error(monkeypatch) -> None:
    calls = {"count": 0}

    async def no_sleep(_seconds: float) -> None:
        return None

    monkeypatch.setattr("app.llm.asyncio.sleep", no_sleep)

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        if calls["count"] == 1:
            return httpx.Response(503, json={"detail": "temporaire"})
        return httpx.Response(200, json={"choices": [{"message": {"content": "Après retry"}}]})

    provider = MistralLlmProvider(mistral_settings(), transport=httpx.MockTransport(handler))
    assert asyncio.run(provider.generate("Système", "Bonjour")).text == "Après retry"
    assert calls["count"] == 2


def test_llm_fallback_without_key_is_explicit() -> None:
    service = LlmService(Settings(llm_provider="mistral", mistral_api_key=None))
    result = asyncio.run(service.generate("Système", "Question", local_fallback_text="Réponse locale", force_llm=True))
    assert result.text == "Réponse locale"
    assert result.provider == "local"
    assert result.fallback_used is True
    assert "MISTRAL_API_KEY" in (result.fallback_reason or "")


def test_llm_fallback_after_mistral_http_error() -> None:
    provider = MistralLlmProvider(
        mistral_settings(),
        transport=httpx.MockTransport(lambda request: httpx.Response(400, json={"detail": "requête invalide"})),
    )
    service = LlmService(mistral_settings(), mistral_provider=provider)
    result = asyncio.run(service.generate("Système", "Question", local_fallback_text="Repli sûr"))
    assert result.text == "Repli sûr"
    assert result.fallback_used is True
    assert "Appel Mistral impossible" in (result.fallback_reason or "")
