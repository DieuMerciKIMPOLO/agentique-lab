from __future__ import annotations

import asyncio
import base64
import binascii
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from ..auth import LOCAL_USER, AuthError, TokenError
from ..observability import bind_context, log_event
from ..state import Container
from ..store import current_tenant, new_id
from ..voice import VoiceProviderError
from .dependencies import get_ws_container

router = APIRouter(tags=["harness vocal"])

# Codes de fermeture applicatifs (plage privée 4000-4999).
WS_CLOSE_UNAUTHORIZED = 4401
WS_CLOSE_FORBIDDEN = 4403


async def authenticate_websocket(websocket: WebSocket, container: Container) -> dict[str, Any] | None:
    """Authentifie la connexion vocale avant acceptation (v0.6.0).

    Retourne l'utilisateur, ou `None` après avoir fermé la connexion.
    Quand `AUTH_REQUIRED` est inactif, l'utilisateur local historique est
    retourné sans jeton, comme pour l'API REST. Sinon, le jeton JWT est
    lu dans l'en-tête `Authorization: Bearer …` ou le paramètre `token`
    (les navigateurs ne peuvent pas poser d'en-tête sur une WebSocket).
    """
    if not container.settings.auth_required:
        return dict(LOCAL_USER)
    token = websocket.query_params.get("token", "").strip()
    header = websocket.headers.get("authorization", "")
    if not token and header.lower().startswith("bearer "):
        token = header[7:].strip()
    if not token or container.auth is None:
        await websocket.close(code=WS_CLOSE_UNAUTHORIZED)
        return None
    try:
        return container.auth.authenticate(token)
    except (AuthError, TokenError):
        await websocket.close(code=WS_CLOSE_UNAUTHORIZED)
        return None


class VoiceConnection:
    """Gère une connexion vocale sans bloquer la réception des interruptions."""

    def __init__(self, websocket: WebSocket, container: Container, session_id: str) -> None:
        self.websocket = websocket
        self.container = container
        self.session_id = session_id
        self.outgoing: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self.subscription = container.store.subscribe(session_id)
        self.response_task: asyncio.Task[None] | None = None

    async def send(self, message: dict[str, Any]) -> None:
        await self.outgoing.put(message)

    async def sender(self) -> None:
        while True:
            await self.websocket.send_json(await self.outgoing.get())

    async def event_forwarder(self) -> None:
        while True:
            event = await self.subscription.get()
            await self.send({"type": "event", "event": event})

    async def launch_background_task(self, text: str) -> None:
        lowered = text.lower()
        if any(word in lowered for word in ("document", "rag", "recherche")):
            task = await self.container.orchestrator.create_task(
                "rag_answer",
                {
                    "query": text,
                    "limit": 3,
                    "use_llm": self.container.settings.llm_provider == "mistral",
                },
                session_id=self.session_id,
                timeout_seconds=self.container.settings.task_timeout_seconds,
            )
        else:
            task = await self.container.orchestrator.create_task(
                "demo_long",
                {"duration_seconds": 4, "summary": f"Tâche issue du tour vocal : {text[:120]}"},
                session_id=self.session_id,
                timeout_seconds=self.container.settings.task_timeout_seconds,
            )
        await self.send({"type": "voice.task_launched", "task": self.container.orchestrator.public_task(task)})

    async def stream_turn(self, text: str, launch_task: bool) -> None:
        correlation_id = new_id("corr")
        await self.send(
            {
                "type": "voice.transcript_partial",
                "session_id": self.session_id,
                "correlation_id": correlation_id,
                "text": text,
            }
        )
        await self.container.store.publish(
            "voice.turn_received",
            session_id=self.session_id,
            correlation_id=correlation_id,
            payload={"text": text},
        )
        if launch_task:
            await self.launch_background_task(text)

        response, provider, fallback_used = await self.container.voice.response(text)
        for index, segment in enumerate(self.container.voice.segments(response)):
            await asyncio.sleep(0.12)
            await self.send(
                {
                    "type": "voice.response_segment",
                    "session_id": self.session_id,
                    "correlation_id": correlation_id,
                    "index": index,
                    "text": segment,
                    "provider": provider,
                    "fallback_used": fallback_used,
                }
            )
        await self.send(
            {
                "type": "voice.response_complete",
                "session_id": self.session_id,
                "correlation_id": correlation_id,
                "text": response,
                "provider": provider,
                "fallback_used": fallback_used,
            }
        )
        await self.send_synthesized_audio(response, correlation_id)

    async def send_synthesized_audio(self, text: str, correlation_id: str) -> None:
        """Synthèse serveur (TTS) de la réponse, en message séparé.

        Un échec ou une désactivation du TTS ne casse jamais le tour
        texte : l'audio est un complément, pas un prérequis.
        """
        try:
            audio = await self.container.voice.synthesize(text)
        except VoiceProviderError:
            return
        self.container.observability.metrics.inc("agentique_voice_tts_total", {"provider": audio.provider})
        await self.send(
            {
                "type": "voice.audio",
                "session_id": self.session_id,
                "correlation_id": correlation_id,
                "media_type": audio.media_type,
                "provider": audio.provider,
                "is_stub": audio.is_stub,
                "audio_base64": base64.b64encode(audio.audio).decode(),
            }
        )

    async def handle_audio_turn(self, message: dict[str, Any]) -> None:
        """Tour audio : transcription serveur (ASR) puis tour texte habituel."""
        encoded = str(message.get("audio_base64", ""))
        try:
            audio = base64.b64decode(encoded, validate=True)
        except (binascii.Error, ValueError):
            await self.send({"type": "error", "detail": "Audio base64 illisible"})
            return
        if not audio:
            await self.send({"type": "error", "detail": "Audio vide"})
            return
        if len(audio) > self.container.settings.voice_audio_max_bytes:
            await self.send({"type": "error", "detail": "Audio trop volumineux"})
            return
        try:
            transcript = await self.container.voice.transcribe(
                audio,
                media_type=str(message.get("media_type", "audio/wav")),
                language=message.get("language"),
            )
        except VoiceProviderError as exc:
            await self.send({"type": "error", "detail": str(exc)})
            return
        self.container.observability.metrics.inc("agentique_voice_asr_total", {"provider": transcript.provider})
        await self.send(
            {
                "type": "voice.transcript_final",
                "session_id": self.session_id,
                "text": transcript.text,
                "provider": transcript.provider,
                "is_stub": transcript.is_stub,
            }
        )
        if self.response_task and not self.response_task.done():
            self.response_task.cancel()
        self.response_task = asyncio.create_task(
            self.stream_turn(transcript.text, bool(message.get("launch_task", False)))
        )

    async def handle_message(self, message: dict[str, Any]) -> None:
        message_type = message.get("type")
        known = {"ping", "voice_turn", "audio_turn", "interrupt", "launch_task"}
        self.container.observability.metrics.inc(
            "agentique_websocket_messages_total", {"type": message_type if message_type in known else "unknown"}
        )
        if message_type == "ping":
            await self.send({"type": "pong", "session_id": self.session_id})
        elif message_type == "voice_turn":
            text = str(message.get("text", "")).strip()[:4_000]
            if not text:
                await self.send({"type": "error", "detail": "Texte vocal vide"})
                return
            if self.response_task and not self.response_task.done():
                self.response_task.cancel()
            self.response_task = asyncio.create_task(self.stream_turn(text, bool(message.get("launch_task", False))))
        elif message_type == "audio_turn":
            await self.handle_audio_turn(message)
        elif message_type == "interrupt":
            if self.response_task and not self.response_task.done():
                self.response_task.cancel()
            await self.send({"type": "voice.interrupted", "session_id": self.session_id})
            await self.container.store.publish("voice.interrupted", session_id=self.session_id)
        elif message_type == "launch_task":
            task = await self.container.orchestrator.create_task(
                "demo_long",
                {"duration_seconds": float(message.get("duration_seconds", 4))},
                session_id=self.session_id,
                timeout_seconds=self.container.settings.task_timeout_seconds,
            )
            await self.send(
                {
                    "type": "voice.task_launched",
                    "task": self.container.orchestrator.public_task(task),
                }
            )
        else:
            await self.send({"type": "error", "detail": f"Type de message inconnu: {message_type}"})

    async def run(self) -> None:
        sender_task = asyncio.create_task(self.sender())
        forwarder_task = asyncio.create_task(self.event_forwarder())
        await self.send(
            {
                "type": "connected",
                "session_id": self.session_id,
                "llm": self.container.llm.status,
                "voice": self.container.voice.status,
            }
        )
        try:
            while True:
                await self.handle_message(await self.websocket.receive_json())
        except WebSocketDisconnect:
            pass
        finally:
            if self.response_task and not self.response_task.done():
                self.response_task.cancel()
            sender_task.cancel()
            forwarder_task.cancel()
            self.container.store.unsubscribe(self.session_id, self.subscription)
            await asyncio.gather(sender_task, forwarder_task, return_exceptions=True)


@router.websocket("/ws/sessions/{session_id}")
async def session_websocket(websocket: WebSocket, session_id: str) -> None:
    container = get_ws_container(websocket)
    user = await authenticate_websocket(websocket, container)
    if user is None:
        return  # Connexion fermée avant acceptation (jeton absent ou invalide).
    await websocket.accept()
    current_tenant.set({"organization_id": user["organization_id"], "user_id": user["id"]})
    container.websocket_connections += 1
    container.observability.metrics.inc("agentique_websocket_connections_total")
    if session_id not in container.store.sessions:
        session_id = container.store.create_session("Session WebSocket")["id"]
    try:
        with bind_context(session_id=session_id):
            log_event("websocket.connected")
            await VoiceConnection(websocket, container, session_id).run()
    finally:
        container.websocket_connections = max(0, container.websocket_connections - 1)
        log_event("websocket.disconnected", session_id=session_id)
