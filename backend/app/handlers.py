from __future__ import annotations

import asyncio
from typing import Any

from .orchestrator import Handler, ProgressCallback
from .services.incident_service import IncidentService
from .services.rag_service import RagService


def build_handlers(incidents: IncidentService, rag: RagService) -> dict[str, Handler]:
    """Relie les types de tâches publiques aux services métier."""

    async def demo_long(payload: dict[str, Any], progress: ProgressCallback) -> dict[str, Any]:
        duration = max(0.1, min(float(payload.get("duration_seconds", 4)), 30.0))
        steps = 5
        for step in range(1, steps + 1):
            await asyncio.sleep(duration / steps)
            await progress(step * 20, f"Étape {step}/{steps} terminée")
        return {"summary": payload.get("summary", "Tâche longue de démonstration terminée"), "steps": steps}

    async def incident_analysis(payload: dict[str, Any], progress: ProgressCallback) -> dict[str, Any]:
        await progress(20, "Extraction des preuves")
        incident = incidents.create(str(payload.get("title", "Incident data")), str(payload["logs"]))
        await progress(70, "Diagnostic structuré produit")
        if payload.get("enrich_with_llm"):
            incident["llm_enrichment"] = await incidents.enrich(incident, str(payload["logs"]))
        await progress(100, "En attente d'approbation humaine")
        return incident

    async def rag_search(payload: dict[str, Any], progress: ProgressCallback) -> dict[str, Any]:
        await progress(40, "Recherche dans l'index local")
        results = rag.search(str(payload["query"]), int(payload.get("limit", 5)))
        await progress(100, "Citations prêtes")
        return {"query": payload["query"], "results": results}

    async def rag_answer(payload: dict[str, Any], progress: ProgressCallback) -> dict[str, Any]:
        await progress(35, "Recherche documentaire")
        return await rag.answer(
            str(payload["query"]),
            int(payload.get("limit", 5)),
            bool(payload.get("use_llm")),
        )

    return {
        "demo_long": demo_long,
        "incident_analysis": incident_analysis,
        "rag_search": rag_search,
        "rag_answer": rag_answer,
    }
