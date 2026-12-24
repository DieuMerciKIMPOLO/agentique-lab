from __future__ import annotations

import asyncio
import uuid
from collections import defaultdict
from datetime import UTC, datetime
from typing import Any


def now_iso() -> str:
    return datetime.now(UTC).isoformat()


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:16]}"


class Store:
    """État de démonstration en mémoire.

    L'interface est volontairement petite afin de pouvoir la remplacer par
    PostgreSQL/Redis sans modifier l'orchestrateur ni les endpoints.
    """

    def __init__(self) -> None:
        self.sessions: dict[str, dict[str, Any]] = {}
        self.tasks: dict[str, dict[str, Any]] = {}
        self.incidents: dict[str, dict[str, Any]] = {}
        self.workflow_executions: dict[str, dict[str, Any]] = {}
        self.events: list[dict[str, Any]] = []
        self.audit: list[dict[str, Any]] = []
        self._subscribers: dict[str, set[asyncio.Queue[dict[str, Any]]]] = defaultdict(set)

    def create_session(self, title: str) -> dict[str, Any]:
        session = {
            "id": new_id("session"),
            "title": title,
            "status": "active",
            "created_at": now_iso(),
            "updated_at": now_iso(),
        }
        self.sessions[session["id"]] = session
        return session

    def audit_log(self, action: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
        entry = {
            "id": new_id("audit"),
            "action": action,
            "details": details or {},
            "created_at": now_iso(),
        }
        self.audit.append(entry)
        return entry

    async def publish(
        self,
        event_type: str,
        *,
        session_id: str | None = None,
        correlation_id: str | None = None,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        event = {
            "id": new_id("event"),
            "type": event_type,
            "session_id": session_id,
            "correlation_id": correlation_id or new_id("corr"),
            "payload": payload or {},
            "created_at": now_iso(),
        }
        self.events.append(event)
        targets = set(self._subscribers.get(session_id or "", set()))
        targets.update(self._subscribers.get("*", set()))
        for queue in targets:
            await queue.put(event)
        return event

    def subscribe(self, session_id: str) -> asyncio.Queue[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=200)
        self._subscribers[session_id].add(queue)
        return queue

    def unsubscribe(self, session_id: str, queue: asyncio.Queue[dict[str, Any]]) -> None:
        self._subscribers[session_id].discard(queue)
