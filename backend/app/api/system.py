from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from fastapi.responses import PlainTextResponse

from ..models import SessionCreate
from .dependencies import ContainerDep, CurrentUser, visible

router = APIRouter(tags=["système"])


@router.get("/api/health")
async def health(container: ContainerDep) -> dict[str, Any]:
    return {
        "status": "ok",
        "service": container.settings.app_name,
        "version": "0.7.0",
        "llm": container.llm.status,
        "voice": container.voice.status,
        "workflows": container.incident_workflows.status,
        "workers": container.settings.worker_count,
        "queue": container.task_queue.name,
        "persistence": "database" if container.repository is not None else "memory",
        "cache": container.cache.name,
        "auth_required": container.settings.auth_required,
    }


@router.post("/api/sessions", status_code=201)
async def create_session(payload: SessionCreate, container: ContainerDep, user: CurrentUser) -> dict[str, Any]:
    session = container.store.create_session(payload.title)
    container.store.audit_log("session.created", {"session_id": session["id"]})
    await container.store.publish("session.created", session_id=session["id"], payload={"session": session})
    return session


@router.get("/api/sessions")
async def list_sessions(container: ContainerDep, user: CurrentUser) -> list[dict[str, Any]]:
    return [session for session in container.store.sessions.values() if visible(session, user)]


@router.get("/api/events")
async def list_events(
    container: ContainerDep,
    user: CurrentUser,
    session_id: str | None = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    events = [
        event
        for event in container.store.events
        if visible(event, user) and (session_id is None or event["session_id"] == session_id)
    ]
    return events[-max(1, min(limit, 500)) :]


@router.get("/api/audit")
async def list_audit(container: ContainerDep, user: CurrentUser, limit: int = 100) -> list[dict[str, Any]]:
    entries = [entry for entry in container.store.audit if visible(entry, user)]
    return entries[-max(1, min(limit, 500)) :]


def _runtime(container: ContainerDep) -> dict[str, Any]:
    runtime: dict[str, Any] = {
        "workers_configured": container.settings.worker_count,
        "workers_active": len(container.orchestrator.workers),
        "queue_depth": container.orchestrator.queue.depth(),
        "queue_backend": container.orchestrator.queue.name,
        "tasks_running": len(container.orchestrator.running),
        "quotas": container.orchestrator.quota_snapshot(),
        "websocket_connections": container.websocket_connections,
        "sessions": len(container.store.sessions),
        "events": len(container.store.events),
        "audit_entries": len(container.store.audit),
    }
    metrics = container.observability.metrics
    metrics.set_gauge("agentique_workers_configured", runtime["workers_configured"])
    metrics.set_gauge("agentique_workers_active", runtime["workers_active"])
    metrics.set_gauge("agentique_task_queue_depth", runtime["queue_depth"])
    metrics.set_gauge("agentique_tasks_running", runtime["tasks_running"])
    metrics.set_gauge("agentique_websocket_connections", runtime["websocket_connections"])
    return runtime


@router.get("/api/observability")
async def observability(container: ContainerDep) -> dict[str, Any]:
    """Vue JSON pour le panneau React, sans secret ni contenu métier."""
    return container.observability.snapshot(_runtime(container))


@router.get("/metrics", response_class=PlainTextResponse)
async def metrics(container: ContainerDep) -> PlainTextResponse:
    _runtime(container)
    return PlainTextResponse(
        container.observability.metrics.render_prometheus(),
        media_type="text/plain; version=0.0.4; charset=utf-8",
    )
