from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from ..models import IncidentWorkflowCreate, WorkflowApproval
from .dependencies import ContainerDep, CurrentUser

router = APIRouter(prefix="/api/workflows", tags=["workflows"])


@router.get("/status")
async def workflow_status(container: ContainerDep, user: CurrentUser) -> dict[str, Any]:
    return container.incident_workflows.status


@router.post("/incidents", status_code=202)
async def start_incident_workflow(
    payload: IncidentWorkflowCreate, container: ContainerDep, user: CurrentUser
) -> dict[str, Any]:
    return await container.incident_workflows.start(
        title=payload.title,
        logs=payload.logs,
        session_id=payload.session_id,
        idempotency_key=payload.idempotency_key,
    )


@router.get("/incidents/{execution_id}")
async def get_incident_workflow(execution_id: str, container: ContainerDep, user: CurrentUser) -> dict[str, Any]:
    record = await container.incident_workflows.get(execution_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Exécution workflow introuvable")
    return record


@router.post("/incidents/{execution_id}/approval")
async def approve_incident_workflow(
    execution_id: str, payload: WorkflowApproval, container: ContainerDep, user: CurrentUser
) -> dict[str, Any]:
    record = await container.incident_workflows.decide(execution_id, approved=payload.approved, comment=payload.comment)
    if record is None:
        raise HTTPException(status_code=404, detail="Exécution workflow introuvable")
    return record


@router.post("/incidents/{execution_id}/cancel")
async def cancel_incident_workflow(execution_id: str, container: ContainerDep, user: CurrentUser) -> dict[str, Any]:
    record = await container.incident_workflows.cancel(execution_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Exécution workflow introuvable")
    return record
