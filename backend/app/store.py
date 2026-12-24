from __future__ import annotations

import asyncio
import contextvars
import uuid
from collections import defaultdict
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .repository import Repository


def now_iso() -> str:
    return datetime.now(UTC).isoformat()


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:16]}"


# Tenant courant de la requête (organisation + utilisateur), positionné par
# la dépendance d'authentification. Hors requête authentifiée, le tenant
# local historique est utilisé : l'isolation reste explicite et testable.
current_tenant: contextvars.ContextVar[dict[str, Any] | None] = contextvars.ContextVar("current_tenant", default=None)

LOCAL_TENANT: dict[str, Any] = {"organization_id": "local", "user_id": None}


def stamp(record: dict[str, Any]) -> dict[str, Any]:
    tenant = current_tenant.get() or LOCAL_TENANT
    record.setdefault("organization_id", tenant.get("organization_id", "local"))
    record.setdefault("user_id", tenant.get("user_id"))
    return record


class Store:
    """État applicatif : mémoire vive + persistance optionnelle (v0.4.0).

    Sans repository, le comportement historique en mémoire est conservé.
    Avec un repository (SQLite local ou PostgreSQL), sessions, tâches,
    événements, audit et incidents sont écrits en base et rechargés au
    démarrage : l'état survit à un redémarrage du processus.
    """

    def __init__(self, repository: Repository | None = None) -> None:
        self.repository = repository
        self.sessions: dict[str, dict[str, Any]] = {}
        self.tasks: dict[str, dict[str, Any]] = {}
        self.incidents: dict[str, dict[str, Any]] = {}
        self.workflow_executions: dict[str, dict[str, Any]] = {}
        self.events: list[dict[str, Any]] = []
        self.audit: list[dict[str, Any]] = []
        self._subscribers: dict[str, set[asyncio.Queue[dict[str, Any]]]] = defaultdict(set)

    # -- persistance -------------------------------------------------------
    def load_persisted(self, organization_id: str = "local") -> None:
        """Recharge en mémoire l'état d'une organisation depuis la base."""
        if self.repository is None:
            return
        for session in self.repository.list_sessions(organization_id):
            self.sessions[session["id"]] = session
        for task in self.repository.list_tasks(organization_id):
            self.tasks[task["id"]] = task
        for incident in self.repository.list_incidents(organization_id):
            self.incidents[incident["id"]] = incident
        self.events.extend(self.repository.list_events(organization_id))
        self.audit.extend(self.repository.list_audit(organization_id))

    def load_all_persisted(self) -> None:
        """Recharge toutes les organisations connues (démarrage mono-processus)."""
        if self.repository is None:
            return
        from sqlalchemy import select

        from .db import Organization

        with self.repository._sessions() as session:
            organization_ids = [row[0] for row in session.execute(select(Organization.id)).all()]
        for organization_id in ["local", *organization_ids]:
            self.load_persisted(organization_id)

    def sync_task(self, task: dict[str, Any]) -> None:
        if self.repository is not None:
            self.repository.save_task(stamp(task))

    def sync_incident(self, incident: dict[str, Any]) -> None:
        if self.repository is not None:
            self.repository.save_incident(stamp(incident))

    def create_session(self, title: str) -> dict[str, Any]:
        session = stamp(
            {
                "id": new_id("session"),
                "title": title,
                "status": "active",
                "created_at": now_iso(),
                "updated_at": now_iso(),
            }
        )
        self.sessions[session["id"]] = session
        if self.repository is not None:
            self.repository.save_session(session)
        return session

    def audit_log(self, action: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
        entry = stamp(
            {
                "id": new_id("audit"),
                "action": action,
                "details": details or {},
                "created_at": now_iso(),
            }
        )
        self.audit.append(entry)
        if self.repository is not None:
            self.repository.append_audit(entry)
        return entry

    async def publish(
        self,
        event_type: str,
        *,
        session_id: str | None = None,
        correlation_id: str | None = None,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        event = stamp(
            {
                "id": new_id("event"),
                "type": event_type,
                "session_id": session_id,
                "correlation_id": correlation_id or new_id("corr"),
                "payload": payload or {},
                "created_at": now_iso(),
            }
        )
        self.events.append(event)
        if self.repository is not None:
            self.repository.append_event(event)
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
