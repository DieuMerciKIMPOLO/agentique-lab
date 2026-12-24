from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from ..observability import bind_context, log_event
from ..state import Container
from ..store import new_id
from .dependencies import get_ws_container

router = APIRouter(tags=["harness vocal"])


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

    async def handle_message(self, message: dict[str, Any]) -> None:
        message_type = message.get("type")
        known = {"ping", "voice_turn", "interrupt", "launch_task"}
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
        await self.send({"type": "connected", "session_id": self.session_id, "llm": self.container.llm.status})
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
    await websocket.accept()
    container = get_ws_container(websocket)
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
