from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from typing import Protocol

import httpx

from .config import Settings
from .observability import Observability, log_event


@dataclass(frozen=True)
class LlmResult:
    text: str
    provider: str
    model: str | None
    fallback_used: bool = False
    fallback_reason: str | None = None


class LlmProvider(Protocol):
    name: str

    async def generate(self, system_prompt: str, user_prompt: str) -> LlmResult: ...


class LocalLlmProvider:
    """Fournisseur déterministe : aucun réseau, aucune clé, réponses extractives."""

    name = "local"

    async def generate(self, system_prompt: str, user_prompt: str) -> LlmResult:
        # Le mode local ne simule pas un raisonnement génératif. Les services
        # métier fournissent déjà une réponse structurée ; ce texte sert de
        # repli explicite lorsque Mistral est demandé mais indisponible.
        return LlmResult(
            text=user_prompt.strip(),
            provider=self.name,
            model=None,
        )


class MistralLlmProvider:
    name = "mistral"

    def __init__(
        self,
        settings: Settings,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        max_retries: int = 2,
    ) -> None:
        self.settings = settings
        self.transport = transport
        self.max_retries = max_retries

    async def generate(self, system_prompt: str, user_prompt: str) -> LlmResult:
        if not self.settings.mistral_api_key:
            raise RuntimeError("MISTRAL_API_KEY absente")

        payload = {
            "model": self.settings.mistral_model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.2,
        }
        headers = {
            "Authorization": f"Bearer {self.settings.mistral_api_key}",
            "Content-Type": "application/json",
        }
        timeout = httpx.Timeout(self.settings.mistral_timeout_seconds)
        last_error: Exception | None = None

        async with httpx.AsyncClient(
            base_url=self.settings.mistral_base_url,
            headers=headers,
            timeout=timeout,
            transport=self.transport,
        ) as client:
            for attempt in range(self.max_retries + 1):
                try:
                    response = await client.post("/chat/completions", json=payload)
                    if response.status_code in {429, 500, 502, 503, 504} and attempt < self.max_retries:
                        await asyncio.sleep(0.25 * (2**attempt))
                        continue
                    response.raise_for_status()
                    data = response.json()
                    text = data["choices"][0]["message"]["content"].strip()
                    if not text:
                        raise RuntimeError("Réponse Mistral vide")
                    return LlmResult(text=text, provider=self.name, model=self.settings.mistral_model)
                except (httpx.HTTPError, KeyError, IndexError, TypeError, RuntimeError) as exc:
                    last_error = exc
                    if attempt < self.max_retries and isinstance(exc, (httpx.TimeoutException, httpx.TransportError)):
                        await asyncio.sleep(0.25 * (2**attempt))
                        continue
                    break
        raise RuntimeError(f"Appel Mistral impossible: {type(last_error).__name__}") from last_error


class LlmService:
    def __init__(
        self,
        settings: Settings,
        mistral_provider: MistralLlmProvider | None = None,
        observability: Observability | None = None,
    ) -> None:
        self.settings = settings
        self.observability = observability
        self.local = LocalLlmProvider()
        self.mistral = mistral_provider or MistralLlmProvider(settings)

    @property
    def status(self) -> dict:
        return {
            "requested_provider": self.settings.llm_provider,
            "active_provider": "mistral" if self.settings.mistral_configured else "local",
            "mistral_configured": self.settings.mistral_configured,
            "mistral_model": self.settings.mistral_model if self.settings.llm_provider == "mistral" else None,
        }

    async def _generate(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        local_fallback_text: str,
        force_llm: bool = False,
    ) -> LlmResult:
        """Génère avec Mistral si configuré, sinon retourne un repli explicite."""
        if self.settings.llm_provider != "mistral" and not force_llm:
            return LlmResult(text=local_fallback_text, provider="local", model=None)
        if not self.settings.mistral_api_key:
            return LlmResult(
                text=local_fallback_text,
                provider="local",
                model=None,
                fallback_used=True,
                fallback_reason="MISTRAL_API_KEY absente",
            )
        try:
            return await self.mistral.generate(system_prompt, user_prompt)
        except RuntimeError as exc:
            return LlmResult(
                text=local_fallback_text,
                provider="local",
                model=None,
                fallback_used=True,
                fallback_reason=str(exc),
            )

    async def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        local_fallback_text: str,
        force_llm: bool = False,
    ) -> LlmResult:
        started = time.perf_counter()
        try:
            if self.observability:
                with self.observability.tracer.span(
                    "llm.generate", **{"llm.requested_provider": self.settings.llm_provider}
                ):
                    result = await self._generate(
                        system_prompt, user_prompt, local_fallback_text=local_fallback_text, force_llm=force_llm
                    )
            else:
                result = await self._generate(
                    system_prompt, user_prompt, local_fallback_text=local_fallback_text, force_llm=force_llm
                )
        except Exception as exc:
            if self.observability:
                self.observability.record_error("llm", type(exc).__name__, "error")
                self.observability.metrics.inc(
                    "agentique_llm_calls_total",
                    {"provider": self.settings.llm_provider, "model": "unknown", "status": "error"},
                )
            raise
        duration = time.perf_counter() - started
        status = "fallback" if result.fallback_used else "success"
        if self.observability:
            labels = {"provider": result.provider, "model": result.model or "local", "status": status}
            self.observability.metrics.inc("agentique_llm_calls_total", labels)
            self.observability.metrics.observe(
                "agentique_llm_duration_seconds",
                duration,
                {"provider": result.provider, "model": result.model or "local"},
            )
        log_event(
            "llm.generate",
            provider=result.provider,
            model=result.model or "local",
            status=status,
            duration_ms=round(duration * 1000, 3),
        )
        return result
