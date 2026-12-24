"""Ports ASR/TTS côté serveur (v0.6.0).

La session vocale ne dépend plus uniquement du navigateur (Web Speech
API) : le backend expose deux ports, `AsrProvider` (audio -> texte) et
`TtsProvider` (texte -> audio), derrière lesquels les moteurs sont
interchangeables par configuration.

Adaptateurs livrés, sans dépendance externe lourde :

- `stub` (défaut) : double de démonstration **explicitement étiqueté**
  (`is_stub=True`). L'ASR renvoie une transcription marquée comme telle ;
  le TTS produit un WAV de silence valide (module `wave` de la
  bibliothèque standard), utile pour tester le transport et le protocole
  de bout en bout. Ce n'est **pas** un moteur de parole.
- `command` : délègue à une commande externe configurée (l'audio ou le
  texte passe par stdin, le résultat arrive sur stdout). C'est le point
  d'extension documenté pour brancher un vrai moteur local, par exemple
  `whisper` (ASR) ou `piper` (TTS), sans modifier le cœur.
- `disabled` : tout appel échoue proprement (`VoiceProviderError`), la
  session vocale reste utilisable en mode texte.

Voir docs/modules/voix-serveur.md et l'ADR-0007 (transport WebSocket
maintenant, conception WebRTC).
"""

from __future__ import annotations

import asyncio
import io
import shlex
import wave
from dataclasses import dataclass
from typing import Protocol

from .config import Settings


class VoiceProviderError(RuntimeError):
    """Échec propre d'un fournisseur vocal (désactivé, commande en échec…)."""


@dataclass(frozen=True)
class Transcript:
    text: str
    provider: str
    language: str | None = None
    is_stub: bool = False


@dataclass(frozen=True)
class SynthesizedAudio:
    audio: bytes
    media_type: str
    provider: str
    is_stub: bool = False


class AsrProvider(Protocol):
    name: str

    async def transcribe(self, audio: bytes, *, media_type: str, language: str | None = None) -> Transcript: ...


class TtsProvider(Protocol):
    name: str

    async def synthesize(self, text: str, *, language: str | None = None) -> SynthesizedAudio: ...


def _silent_wav(duration_seconds: float = 0.4, sample_rate: int = 16_000) -> bytes:
    """WAV PCM muet valide, généré avec la bibliothèque standard."""
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(b"\x00\x00" * int(sample_rate * duration_seconds))
    return buffer.getvalue()


class StubAsrProvider:
    name = "stub"

    async def transcribe(self, audio: bytes, *, media_type: str, language: str | None = None) -> Transcript:
        if not audio:
            raise VoiceProviderError("Audio vide : rien à transcrire")
        return Transcript(
            text="[transcription de démonstration — moteur ASR stub, aucun audio analysé]",
            provider=self.name,
            language=language,
            is_stub=True,
        )


class StubTtsProvider:
    name = "stub"

    async def synthesize(self, text: str, *, language: str | None = None) -> SynthesizedAudio:
        # Durée indicative proportionnelle au texte, bornée.
        duration = min(3.0, max(0.3, len(text) / 90.0))
        return SynthesizedAudio(audio=_silent_wav(duration), media_type="audio/wav", provider=self.name, is_stub=True)


class DisabledAsrProvider:
    name = "disabled"

    async def transcribe(self, audio: bytes, *, media_type: str, language: str | None = None) -> Transcript:
        raise VoiceProviderError("ASR serveur désactivé (ASR_PROVIDER=disabled) : utilisez le mode texte")


class DisabledTtsProvider:
    name = "disabled"

    async def synthesize(self, text: str, *, language: str | None = None) -> SynthesizedAudio:
        raise VoiceProviderError("TTS serveur désactivé (TTS_PROVIDER=disabled)")


async def _run_command(command: str, payload: bytes, timeout_seconds: float) -> bytes:
    try:
        process = await asyncio.create_subprocess_exec(
            *shlex.split(command),
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    except (OSError, ValueError) as exc:
        raise VoiceProviderError(f"Commande vocale illisible ou introuvable : {command!r}") from exc
    try:
        stdout, stderr = await asyncio.wait_for(process.communicate(payload), timeout=timeout_seconds)
    except TimeoutError as exc:
        process.kill()
        raise VoiceProviderError(f"Commande vocale trop lente (> {timeout_seconds:.0f}s) : {command!r}") from exc
    if process.returncode != 0:
        detail = stderr.decode("utf-8", errors="replace").strip()[:300]
        raise VoiceProviderError(f"Commande vocale en échec ({process.returncode}) : {detail}")
    return stdout


class CommandAsrProvider:
    """ASR délégué à une commande externe : audio sur stdin, texte sur stdout.

    Exemple (extension documentée) : `ASR_COMMAND="whisper-cli -f - --output-txt"`.
    """

    name = "command"

    def __init__(self, command: str, timeout_seconds: float = 60.0) -> None:
        if not command.strip():
            raise VoiceProviderError("ASR_PROVIDER=command exige ASR_COMMAND")
        self.command = command
        self.timeout_seconds = timeout_seconds

    async def transcribe(self, audio: bytes, *, media_type: str, language: str | None = None) -> Transcript:
        stdout = await _run_command(self.command, audio, self.timeout_seconds)
        text = stdout.decode("utf-8", errors="replace").strip()
        if not text:
            raise VoiceProviderError("La commande ASR n'a produit aucune transcription")
        return Transcript(text=text, provider=self.name, language=language)


class CommandTtsProvider:
    """TTS délégué à une commande externe : texte sur stdin, WAV sur stdout.

    Exemple (extension documentée) : `TTS_COMMAND="piper --model fr_FR.onnx --output_file -"`.
    """

    name = "command"

    def __init__(self, command: str, timeout_seconds: float = 60.0) -> None:
        if not command.strip():
            raise VoiceProviderError("TTS_PROVIDER=command exige TTS_COMMAND")
        self.command = command
        self.timeout_seconds = timeout_seconds

    async def synthesize(self, text: str, *, language: str | None = None) -> SynthesizedAudio:
        audio = await _run_command(self.command, text.encode("utf-8"), self.timeout_seconds)
        if not audio:
            raise VoiceProviderError("La commande TTS n'a produit aucun audio")
        return SynthesizedAudio(audio=audio, media_type="audio/wav", provider=self.name)


def build_asr_provider(settings: Settings) -> AsrProvider:
    provider = settings.asr_provider
    if provider == "stub":
        return StubAsrProvider()
    if provider == "command":
        return CommandAsrProvider(settings.asr_command or "", settings.voice_command_timeout_seconds)
    if provider == "disabled":
        return DisabledAsrProvider()
    raise VoiceProviderError(f"ASR_PROVIDER inconnu : {provider!r} (attendu : stub, command, disabled)")


def build_tts_provider(settings: Settings) -> TtsProvider:
    provider = settings.tts_provider
    if provider == "stub":
        return StubTtsProvider()
    if provider == "command":
        return CommandTtsProvider(settings.tts_command or "", settings.voice_command_timeout_seconds)
    if provider == "disabled":
        return DisabledTtsProvider()
    raise VoiceProviderError(f"TTS_PROVIDER inconnu : {provider!r} (attendu : stub, command, disabled)")
