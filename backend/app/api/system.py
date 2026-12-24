from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from fastapi.responses import PlainTextResponse

from ..models import SessionCreate
from .dependencies import ContainerDep

router = APIRouter(tags=["système"])


@router.get("/api/health")
async def health(container: ContainerDep) -> dict[str, Any]:
    return {
        "status": "ok",
        "service": container.settings.app_name,
        "version": "0.3.0",
        "llm": container.llm.status,
        "workflows": container.incident_workflows.status,
        "workers": container.settings.worker_count,
    }


@router.post("/api/sessions", status_code=201)
async def create_session(payload: SessionCreate, container: ContainerDep) -> dict[str, Any]:
    session = container.store.create_session(payload.title)
    container.store.audit_log("session.created", {"session_id": session["id"]})
    await container.store.publish("session.created", session_id=session["id"], payload={"session": session})
    return session


@router.get("/api/sessions")
async def list_sessions(container: ContainerDep) -> list[dict[str, Any]]:
    return list(container.store.sessions.values())


@router.get("/api/events")
async def list_events(
    container: ContainerDep,
    session_id: str | None = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    events = [event for event in container.store.events if session_id is None or event["session_id"] == session_id]
    return events[-max(1, min(limit, 500)) :]


@router.get("/api/audit")
async def list_audit(container: ContainerDep, limit: int = 100) -> list[dict[str, Any]]:
    return container.store.audit[-max(1, min(limit, 500)) :]


def _runtime(container: ContainerDep) -> dict[str, Any]:
    runtime = {
        "workers_configured": container.settings.worker_count,
        "workers_active": len(container.orchestrator.workers),
        "queue_depth": container.orchestrator.queue.qsize(),
        "tasks_running": len(container.orchestrator.running),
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
