"""Ports ASR/TTS serveur (v0.6.0) : stub étiqueté, commande externe, désactivé."""

from __future__ import annotations

import asyncio
import sys

import pytest

from app.config import Settings
from app.voice import (
    VoiceProviderError,
    build_asr_provider,
    build_tts_provider,
)

pytestmark = pytest.mark.unit


def test_stub_asr_labels_itself_and_requires_audio() -> None:
    provider = build_asr_provider(Settings(asr_provider="stub"))
    transcript = asyncio.run(provider.transcribe(b"faux-audio", media_type="audio/wav"))
    assert transcript.is_stub is True
    assert transcript.provider == "stub"
    assert "démonstration" in transcript.text
    with pytest.raises(VoiceProviderError):
        asyncio.run(provider.transcribe(b"", media_type="audio/wav"))


def test_stub_tts_produces_valid_wav() -> None:
    provider = build_tts_provider(Settings(tts_provider="stub"))
    audio = asyncio.run(provider.synthesize("Bonjour le harness vocal."))
    assert audio.is_stub is True
    assert audio.media_type == "audio/wav"
    assert audio.audio[:4] == b"RIFF"
    assert len(audio.audio) > 100


def test_disabled_providers_fail_cleanly() -> None:
    asr = build_asr_provider(Settings(asr_provider="disabled"))
    tts = build_tts_provider(Settings(tts_provider="disabled"))
    with pytest.raises(VoiceProviderError, match="désactivé"):
        asyncio.run(asr.transcribe(b"x", media_type="audio/wav"))
    with pytest.raises(VoiceProviderError, match="désactivé"):
        asyncio.run(tts.synthesize("texte"))


def test_command_asr_reads_transcript_from_stdout() -> None:
    command = f"{sys.executable} -c \"import sys; sys.stdout.write('transcription externe')\""
    provider = build_asr_provider(Settings(asr_provider="command", asr_command=command))
    transcript = asyncio.run(provider.transcribe(b"audio", media_type="audio/wav"))
    assert transcript.text == "transcription externe"
    assert transcript.is_stub is False


def test_command_tts_reads_audio_from_stdout() -> None:
    command = f"{sys.executable} -c \"import sys; sys.stdout.buffer.write(b'RIFF-fake')\""
    provider = build_tts_provider(Settings(tts_provider="command", tts_command=command))
    audio = asyncio.run(provider.synthesize("à synthétiser"))
    assert audio.audio == b"RIFF-fake"


def test_command_provider_failures_are_clean() -> None:
    failing = f'{sys.executable} -c "import sys; sys.exit(3)"'
    provider = build_asr_provider(Settings(asr_provider="command", asr_command=failing))
    with pytest.raises(VoiceProviderError, match="en échec"):
        asyncio.run(provider.transcribe(b"audio", media_type="audio/wav"))
    with pytest.raises(VoiceProviderError, match="exige"):
        build_asr_provider(Settings(asr_provider="command", asr_command=None))


def test_unknown_provider_is_rejected() -> None:
    with pytest.raises(VoiceProviderError, match="inconnu"):
        build_asr_provider(Settings(asr_provider="whisper"))
    with pytest.raises(VoiceProviderError, match="inconnu"):
        build_tts_provider(Settings(tts_provider="piper"))
