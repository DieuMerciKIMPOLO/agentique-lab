from __future__ import annotations

from typing import Any

from ..incidents import analyze_incident
from ..llm import LlmService
from ..observability import Observability
from ..store import Store, new_id, now_iso


class IncidentService:
    """Crée et enrichit les diagnostics, sans jamais appliquer de correctif."""

    def __init__(self, store: Store, llm: LlmService, observability: Observability | None = None) -> None:
        self.store = store
        self.llm = llm
        self.observability = observability

    def create(self, title: str, logs: str) -> dict[str, Any]:
        if self.observability:
            with self.observability.tracer.span("incident.analyze"):
                analyzed = analyze_incident(title, logs)
        else:
            analyzed = analyze_incident(title, logs)
        incident = {"id": new_id("incident"), "created_at": now_iso(), **analyzed}
        self.store.incidents[incident["id"]] = incident
        self.store.sync_incident(incident)
        return incident

    async def enrich(self, incident: dict[str, Any], logs: str) -> dict[str, Any]:
        fallback = (
            f"Diagnostic local : {incident['diagnosis']}. "
            f"Cause probable : {incident['probable_cause']} "
            f"Correctif proposé : {incident['proposed_fix']}"
        )
        result = await self.llm.generate(
            system_prompt=(
                "Tu es un expert data engineering. Enrichis le diagnostic en français, "
                "sans inventer de preuve. Distingue faits, hypothèses et validations. "
                "Ne propose aucune action destructive."
            ),
            user_prompt=f"Diagnostic structuré: {incident}\n\nExtraits de logs:\n{logs[:12_000]}",
            local_fallback_text=fallback,
            force_llm=True,
        )
        return {
            "text": result.text,
            "provider": result.provider,
            "model": result.model,
            "fallback_used": result.fallback_used,
            "fallback_reason": result.fallback_reason,
        }

    def decide(self, incident_id: str, approved: bool, comment: str = "") -> dict[str, Any] | None:
        incident = self.store.incidents.get(incident_id)
        if incident is None:
            return None
        incident["status"] = "approved" if approved else "rejected"
        incident["approval_comment"] = comment
        incident["approved_at"] = now_iso() if approved else None
        self.store.audit_log("incident.approval", {"incident_id": incident_id, "approved": approved})
        self.store.sync_incident(incident)
        return incident
