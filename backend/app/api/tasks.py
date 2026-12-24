from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from ..models import TaskCreate
from .dependencies import ContainerDep

router = APIRouter(prefix="/api/tasks", tags=["tâches"])


@router.post("", status_code=202)
async def create_task(payload: TaskCreate, container: ContainerDep) -> dict[str, Any]:
    task = await container.orchestrator.create_task(
        payload.type,
        payload.payload,
        session_id=payload.session_id,
        max_retries=payload.max_retries,
        timeout_seconds=payload.timeout_seconds or container.settings.task_timeout_seconds,
    )
    return container.orchestrator.public_task(task)


@router.get("")
async def list_tasks(container: ContainerDep, session_id: str | None = None) -> list[dict[str, Any]]:
    tasks = [task for task in container.store.tasks.values() if session_id is None or task["session_id"] == session_id]
    return [
        container.orchestrator.public_task(task)
        for task in sorted(tasks, key=lambda item: item["created_at"], reverse=True)
    ]


@router.get("/{task_id}")
async def get_task(task_id: str, container: ContainerDep) -> dict[str, Any]:
    task = container.store.tasks.get(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Tâche introuvable")
    return container.orchestrator.public_task(task)


@router.post("/{task_id}/cancel")
async def cancel_task(task_id: str, container: ContainerDep) -> dict[str, Any]:
    task = await container.orchestrator.cancel_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Tâche introuvable")
    return container.orchestrator.public_task(task)
