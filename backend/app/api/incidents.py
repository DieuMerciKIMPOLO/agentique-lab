from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from ..incidents import EXAMPLES
from ..models import IncidentAnalyze, IncidentApproval
from .dependencies import ContainerDep

router = APIRouter(tags=["incidents"])


@router.get("/api/examples/incidents")
async def incident_examples() -> list[dict[str, Any]]:
    return EXAMPLES


@router.post("/api/incidents/analyze", status_code=201)
async def analyze(payload: IncidentAnalyze, container: ContainerDep) -> dict[str, Any]:
    incident = container.incidents.create(payload.title, payload.logs)
    if payload.enrich_with_llm:
        incident["llm_enrichment"] = await container.incidents.enrich(incident, payload.logs)
    container.store.audit_log("incident.analyzed", {"incident_id": incident["id"], "category": incident["category"]})
    await container.store.publish(
        "incident.analyzed",
        session_id=payload.session_id,
        payload={"incident_id": incident["id"], "category": incident["category"]},
    )
    return incident


@router.get("/api/incidents")
async def list_incidents(container: ContainerDep) -> list[dict[str, Any]]:
    return sorted(container.store.incidents.values(), key=lambda item: item["created_at"], reverse=True)


@router.post("/api/incidents/{incident_id}/approval")
async def approve_incident(
    incident_id: str,
    payload: IncidentApproval,
    container: ContainerDep,
) -> dict[str, Any]:
    incident = container.incidents.decide(incident_id, payload.approved, payload.comment)
    if incident is None:
        raise HTTPException(status_code=404, detail="Incident introuvable")
    await container.store.publish(
        "incident.approval", payload={"incident_id": incident_id, "status": incident["status"]}
    )
    return incident
