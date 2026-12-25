"""Template Mistral Workflows — variante autonome du workflow d'incidents.

Variante **template** du workflow livré et déployé en v0.3.x dans
`examples/mistral-workflows/` (workflow `incident-analysis`) : même
patron (activité de synthèse déterministe, signal d'approbation humaine
`human_approval`, aucune action externe appliquée), mais sous un nom de
workflow distinct — `incident-analysis-template` — pour être déployée
séparément, dans un autre espace Mistral ou un autre projet, sans
toucher au déploiement d'origine.

Ce fichier n'est pas importé par le backend agentique-lab : il est
exécuté par un worker Mistral Workflows (voir `entrypoints/worker.py`
et le README de ce template).
"""

from __future__ import annotations

import asyncio
from datetime import timedelta
from typing import Any

import mistralai.workflows as workflows
from mistralai.workflows import workflow
from pydantic import BaseModel


class IncidentInput(BaseModel):
    incident: dict[str, Any]
    correlation_id: str
    requires_human_approval: bool = True
    external_action_allowed: bool = False


class ApprovalInput(BaseModel):
    approved: bool
    comment: str = ""
    correlation_id: str = ""


class IncidentOutput(BaseModel):
    status: str
    incident_id: str | None = None
    diagnosis: str | None = None
    proposed_fix: str | None = None
    approval: ApprovalInput | None = None
    external_action_applied: bool = False
    correlation_id: str = ""


@workflows.activity()
async def summarize_incident(incident: dict[str, Any]) -> dict[str, Any]:
    """Activité déterministe : reformule le diagnostic déjà structuré."""
    return {
        "incident_id": incident.get("id"),
        "diagnosis": incident.get("diagnosis"),
        "proposed_fix": incident.get("proposed_fix"),
        "validation_plan": incident.get("validation_plan", []),
    }


@workflows.workflow.define(name="incident-analysis-template")
class IncidentAnalysisTemplateWorkflow:
    def __init__(self) -> None:
        self.approval: ApprovalInput | None = None

    @workflows.workflow.signal(name="human_approval")
    async def human_approval(self, approval: ApprovalInput) -> None:
        self.approval = approval

    @workflows.workflow.entrypoint
    async def run(self, payload: IncidentInput) -> IncidentOutput:
        summary = await summarize_incident(payload.incident)
        try:
            await workflow.wait_condition(
                lambda: self.approval is not None,
                timeout=timedelta(hours=24),
            )
        except asyncio.TimeoutError:
            return IncidentOutput(
                status="approval_timeout",
                incident_id=summary.get("incident_id"),
                diagnosis=summary.get("diagnosis"),
                proposed_fix=summary.get("proposed_fix"),
                correlation_id=payload.correlation_id,
            )
        assert self.approval is not None
        return IncidentOutput(
            status="approved" if self.approval.approved else "rejected",
            incident_id=summary.get("incident_id"),
            diagnosis=summary.get("diagnosis"),
            proposed_fix=summary.get("proposed_fix"),
            approval=self.approval,
            external_action_applied=False,
            correlation_id=payload.correlation_id,
        )
