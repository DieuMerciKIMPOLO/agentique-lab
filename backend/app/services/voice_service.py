from __future__ import annotations

import re

from ..config import Settings
from ..llm import LlmService


class VoiceService:
    """Produit la réponse d'un tour conversationnel, locale ou via Mistral."""

    def __init__(self, settings: Settings, llm: LlmService) -> None:
        self.settings = settings
        self.llm = llm

    @staticmethod
    def local_response(text: str) -> str:
        lowered = text.lower()
        if any(word in lowered for word in ("incident", "pyspark", "spark")):
            return (
                "Je peux analyser cet incident en arrière-plan. "
                "Je conserverai les preuves et je demanderai ton approbation avant toute action."
            )
        if any(word in lowered for word in ("document", "rag", "recherche")):
            return (
                "Je lance une recherche documentaire avec citations. "
                "La conversation reste disponible pendant que le worker travaille."
            )
        if any(word in lowered for word in ("bonjour", "salut")):
            return "Bonjour Dieu. Je suis prêt à tester le harness vocal, les incidents data et le RAG."
        return (
            "Bien reçu. Je traite ce tour dans la boucle conversationnelle, "
            "et je peux déléguer les traitements longs à des workers asynchrones."
        )

    async def response(self, text: str) -> tuple[str, str, bool]:
        fallback = self.local_response(text)
        if self.settings.llm_provider != "mistral":
            return fallback, "local", False
        result = await self.llm.generate(
            system_prompt=(
                "Tu es l'assistant vocal d'un prototype d'agent. Réponds en français, "
                "en deux phrases maximum, sans prétendre exécuter une action non confirmée."
            ),
            user_prompt=text,
            local_fallback_text=fallback,
            force_llm=True,
        )
        return result.text, result.provider, result.fallback_used

    @staticmethod
    def segments(text: str) -> list[str]:
        parts = [part.strip() for part in re.split(r"(?<=[.!?])\s+", text) if part.strip()]
        return parts or [text]
