from __future__ import annotations

import re
from typing import Any

from ..config import Settings
from ..llm import LlmService
from ..voice import AsrProvider, SynthesizedAudio, Transcript, TtsProvider, build_asr_provider, build_tts_provider


class VoiceService:
    """Produit la réponse d'un tour conversationnel, locale ou via Mistral.

    v0.6.0 : le service porte aussi les ports ASR/TTS serveur
    (transcription d'un tour audio, synthèse de la réponse), construits
    depuis la configuration et interchangeables (stub, commande externe,
    désactivé).
    """

    def __init__(
        self,
        settings: Settings,
        llm: LlmService,
        asr: AsrProvider | None = None,
        tts: TtsProvider | None = None,
    ) -> None:
        self.settings = settings
        self.llm = llm
        self.asr = asr or build_asr_provider(settings)
        self.tts = tts or build_tts_provider(settings)

    @property
    def status(self) -> dict[str, Any]:
        return {"asr": self.asr.name, "tts": self.tts.name, "transport": "websocket"}

    async def transcribe(self, audio: bytes, *, media_type: str, language: str | None = None) -> Transcript:
        return await self.asr.transcribe(audio, media_type=media_type, language=language)

    async def synthesize(self, text: str, *, language: str | None = None) -> SynthesizedAudio:
        return await self.tts.synthesize(text, language=language)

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
