from __future__ import annotations

import hashlib
from dataclasses import replace
from typing import Any

from ..config import Settings
from ..observability import Observability, log_event
from ..store import Store, new_id, now_iso
from ..workflows import (
    LocalWorkflowProvider,
    MistralWorkflowProvider,
    WorkflowError,
    WorkflowExecution,
    WorkflowProvider,
)
from .incident_service import IncidentService


class IncidentWorkflowService:
    """Cas d'usage v0.3.0 : diagnostic, correctif proposé, validation humaine.

    Le fournisseur distant est optionnel. Sans configuration Mistral complète,
    le service bascule explicitement vers l'adaptateur local. Aucune approbation
    ne déclenche d'action externe dans agentique-lab.
    """

    def __init__(
        self,
        settings: Settings,
        store: Store,
        incidents: IncidentService,
        *,
        provider: WorkflowProvider | None = None,
        local_provider: LocalWorkflowProvider | None = None,
        observability: Observability | None = None,
    ) -> None:
        self.settings = settings
        self.store = store
        self.incidents = incidents
        self.observability = observability
        self.local = local_provider or LocalWorkflowProvider(settings.mistral_workflow_name)
        self.provider = provider or MistralWorkflowProvider(settings, observability=observability)

    @property
    def status(self) -> dict[str, Any]:
        configured = self.settings.mistral_workflows_configured
        return {
            "requested_provider": self.settings.workflow_provider,
            "active_provider": "mistral" if configured else "local",
            "mistral_configured": configured,
            "workflow_name": self.settings.mistral_workflow_name,
            "deployment_name": self.settings.mistral_workflow_deployment_name,
            "approval_signal": self.settings.mistral_workflow_approval_signal,
            "real_mistral_verified": False,
        }

    @staticmethod
    def _execution_id(idempotency_key: str | None) -> str:
        if not idempotency_key:
            return new_id("workflow")
        digest = hashlib.sha256(idempotency_key.encode("utf-8")).hexdigest()[:32]
        return f"agentique-{digest}"

    def _record(
        self,
        execution: WorkflowExecution,
        *,
        incident: dict[str, Any],
        correlation_id: str,
        session_id: str | None,
    ) -> dict[str, Any]:
        record = {
            **execution.as_dict(),
            "incident_id": incident["id"],
            "incident": incident,
            "correlation_id": correlation_id,
            "session_id": session_id,
            "requires_human_approval": execution.status in {"running", "awaiting_approval"},
            "external_action_applied": False,
            "created_at": self.store.workflow_executions.get(execution.execution_id, {}).get("created_at", now_iso()),
            "updated_at": now_iso(),
        }
        self.store.workflow_executions[execution.execution_id] = record
        return record

    async def _fallback_start(
        self,
        *,
        execution_id: str,
        correlation_id: str,
        payload: dict[str, Any],
        reason: str,
    ) -> WorkflowExecution:
        execution = await self.local.start_incident(
            execution_id=execution_id, correlation_id=correlation_id, payload=payload
        )
        return replace(execution, fallback_used=True, fallback_reason=reason)

    async def start(
        self,
        *,
        title: str,
        logs: str,
        session_id: str | None = None,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        execution_id = self._execution_id(idempotency_key)
        existing = self.store.workflow_executions.get(execution_id)
        if existing is not None:
            return existing

        correlation_id = new_id("corr")
        incident = self.incidents.create(title, logs)
        # Ne pas envoyer les logs bruts au fournisseur distant par défaut :
        # le diagnostic structuré suffit au workflow de validation.
        payload = {
            "incident": incident,
            "correlation_id": correlation_id,
            "requires_human_approval": True,
            "external_action_allowed": False,
        }
        if self.settings.workflow_provider != "mistral":
            execution = await self.local.start_incident(
                execution_id=execution_id, correlation_id=correlation_id, payload=payload
            )
        elif not self.settings.mistral_api_key:
            execution = await self._fallback_start(
                execution_id=execution_id,
                correlation_id=correlation_id,
                payload=payload,
                reason="MISTRAL_API_KEY absente",
            )
        else:
            try:
                execution = await self.provider.start_incident(
                    execution_id=execution_id, correlation_id=correlation_id, payload=payload
                )
            except WorkflowError as exc:
                execution = await self._fallback_start(
                    execution_id=execution_id,
                    correlation_id=correlation_id,
                    payload=payload,
                    reason=str(exc),
                )
        record = self._record(execution, incident=incident, correlation_id=correlation_id, session_id=session_id)
        self.store.audit_log(
            "workflow.incident.started",
            {
                "execution_id": execution_id,
                "incident_id": incident["id"],
                "provider": execution.provider,
                "fallback_used": execution.fallback_used,
            },
        )
        await self.store.publish(
            "workflow.incident.started",
            session_id=session_id,
            correlation_id=correlation_id,
            payload={"execution": record},
        )
        if self.observability:
            self.observability.metrics.inc(
                "agentique_workflow_executions_total",
                {"provider": execution.provider, "status": execution.status},
            )
        log_event(
            "workflow.incident.started",
            provider=execution.provider,
            execution_id=execution_id,
            status=execution.status,
            fallback_used=execution.fallback_used,
        )
        return record

    async def get(self, execution_id: str) -> dict[str, Any] | None:
        record = self.store.workflow_executions.get(execution_id)
        if record is None:
            return None
        if record["provider"] != "mistral" or record["status"] in {"completed", "rejected", "cancelled", "failed"}:
            return record
        try:
            execution = await self.provider.get_execution(execution_id)
        except WorkflowError as exc:
            record = {**record, "error": str(exc), "updated_at": now_iso()}
            self.store.workflow_executions[execution_id] = record
            return record
        return self._record(
            execution,
            incident=record["incident"],
            correlation_id=record["correlation_id"],
            session_id=record.get("session_id"),
        )

    async def decide(self, execution_id: str, *, approved: bool, comment: str = "") -> dict[str, Any] | None:
        record = self.store.workflow_executions.get(execution_id)
        if record is None:
            return None
        if record["status"] in {"completed", "rejected", "cancelled", "failed"}:
            return record
        provider = self.provider if record["provider"] == "mistral" else self.local
        try:
            execution = await provider.signal_approval(
                execution_id,
                approved=approved,
                comment=comment,
                correlation_id=record["correlation_id"],
            )
        except WorkflowError as exc:
            record = {**record, "error": str(exc), "updated_at": now_iso()}
            self.store.workflow_executions[execution_id] = record
            return record
        # Le signal distant peut laisser l'exécution RUNNING jusqu'à la fin du
        # worker. Le statut local reflète la décision humaine sans prétendre
        # qu'une action externe a été appliquée.
        if execution.provider == "mistral" and execution.status == "running":
            execution = replace(
                execution,
                status="awaiting_approval",
                result={
                    "approval_signal_sent": True,
                    "approved": approved,
                    "comment": comment,
                    "external_action_applied": False,
                },
            )
        updated = self._record(
            execution,
            incident=record["incident"],
            correlation_id=record["correlation_id"],
            session_id=record.get("session_id"),
        )
        self.incidents.decide(record["incident_id"], approved, comment)
        self.store.audit_log(
            "workflow.incident.approval",
            {"execution_id": execution_id, "approved": approved, "provider": execution.provider},
        )
        await self.store.publish(
            "workflow.incident.approval",
            session_id=record.get("session_id"),
            correlation_id=record["correlation_id"],
            payload={"execution": updated},
        )
        return updated

    async def cancel(self, execution_id: str) -> dict[str, Any] | None:
        record = self.store.workflow_executions.get(execution_id)
        if record is None:
            return None
        if record["status"] in {"completed", "rejected", "cancelled", "failed"}:
            return record
        provider = self.provider if record["provider"] == "mistral" else self.local
        try:
            execution = await provider.cancel_execution(execution_id, correlation_id=record["correlation_id"])
        except WorkflowError as exc:
            record = {**record, "error": str(exc), "updated_at": now_iso()}
            self.store.workflow_executions[execution_id] = record
            return record
        if execution.provider == "mistral" and execution.status == "running":
            execution = replace(execution, status="cancelled")
        updated = self._record(
            execution,
            incident=record["incident"],
            correlation_id=record["correlation_id"],
            session_id=record.get("session_id"),
        )
        self.store.audit_log(
            "workflow.incident.cancelled",
            {"execution_id": execution_id, "provider": execution.provider},
        )
        await self.store.publish(
            "workflow.incident.cancelled",
            session_id=record.get("session_id"),
            correlation_id=record["correlation_id"],
            payload={"execution": updated},
        )
        return updated
