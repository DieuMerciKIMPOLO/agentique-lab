"""Workflow Temporal du template `temporal-workflow`.

Orchestration durable de l'analyse d'incident, en adaptateur
**optionnel** du cœur agentique-lab :

    analyze_incident → attente du signal `human_approval` → record_decision

- le diagnostic est délégué au cœur (activité `analyze_incident`) ;
- l'approbation humaine arrive par un **signal** Temporal : le
  workflow dort, sans consommer de ressource, jusqu'à la décision ou
  l'expiration du délai (24 h par défaut) ;
- la décision est enregistrée dans le cœur (activité
  `record_decision`) ; aucune action externe n'est appliquée.

Le workflow est déterministe : aucun appel réseau, aucune horloge
directe — tout passe par les activités et `workflow.wait_condition`.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from temporalio import workflow

with workflow.unsafe.imports_passed_through():
    from activities import analyze_incident, record_decision

TASK_QUEUE = "agentique-incident-analysis"
APPROVAL_TIMEOUT = timedelta(hours=24)


@workflow.defn
class IncidentAnalysisWorkflow:
    def __init__(self) -> None:
        self._approval: dict[str, Any] | None = None

    @workflow.signal
    async def human_approval(self, decision: dict[str, Any]) -> None:
        """Signal d'approbation humaine : {'approved': bool, 'comment': str}."""
        self._approval = decision

    @workflow.run
    async def run(self, payload: dict[str, Any]) -> dict[str, Any]:
        incident = await workflow.execute_activity(
            analyze_incident,
            payload,
            start_to_close_timeout=timedelta(seconds=60),
        )
        try:
            await workflow.wait_condition(lambda: self._approval is not None, timeout=APPROVAL_TIMEOUT)
        except TimeoutError:
            return {
                "status": "approval_timeout",
                "incident_id": incident.get("id"),
                "external_action_applied": False,
            }
        assert self._approval is not None
        recorded = await workflow.execute_activity(
            record_decision,
            {
                "incident_id": incident.get("id"),
                "approved": bool(self._approval.get("approved")),
                "comment": self._approval.get("comment", ""),
            },
            start_to_close_timeout=timedelta(seconds=60),
        )
        return {
            "status": "approved" if self._approval.get("approved") else "rejected",
            "incident_id": incident.get("id"),
            "incident": recorded,
            "external_action_applied": False,
        }
