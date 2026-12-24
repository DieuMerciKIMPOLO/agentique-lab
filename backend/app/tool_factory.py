from __future__ import annotations

from typing import Any

from .observability import Observability
from .rag import RagIndex
from .services.incident_service import IncidentService
from .store import Store
from .tools import ToolDefinition, ToolRegistry


def build_tool_registry(
    store: Store, rag: RagIndex, incidents: IncidentService, observability: Observability | None = None
) -> ToolRegistry:
    registry = ToolRegistry(observability)

    registry.register(
        ToolDefinition(
            name="rag.search",
            description="Recherche documentaire locale avec citations et provenance.",
            permission="read",
            requires_approval=False,
            input_schema={
                "type": "object",
                "properties": {"query": {"type": "string"}, "limit": {"type": "integer", "default": 5}},
                "required": ["query"],
            },
            handler=lambda args: {"results": rag.search(str(args["query"]), int(args.get("limit", 5)))},
        )
    )
    registry.register(
        ToolDefinition(
            name="incident.analyze",
            description="Analyse déterministe de logs data et proposition de correctif à approuver.",
            permission="read",
            requires_approval=False,
            input_schema={
                "type": "object",
                "properties": {"title": {"type": "string"}, "logs": {"type": "string"}},
                "required": ["logs"],
            },
            handler=lambda args: incidents.create(str(args.get("title", "Incident data")), str(args["logs"])),
        )
    )

    def tasks_summary(_: dict[str, Any]) -> dict[str, Any]:
        statuses = sorted({task["status"] for task in store.tasks.values()})
        return {
            "total": len(store.tasks),
            "by_status": {
                status: sum(1 for task in store.tasks.values() if task["status"] == status) for status in statuses
            },
        }

    registry.register(
        ToolDefinition(
            name="tasks.summary",
            description="Résumé de l'état des tâches de l'orchestrateur.",
            permission="read",
            requires_approval=False,
            input_schema={"type": "object", "properties": {}},
            handler=tasks_summary,
        )
    )

    def approve_incident(args: dict[str, Any]) -> dict[str, Any]:
        incident = incidents.decide(str(args["incident_id"]), approved=True)
        if incident is None:
            raise KeyError("Incident introuvable")
        return incident

    registry.register(
        ToolDefinition(
            name="incident.approve_fix",
            description="Marque un correctif comme approuvé. Aucune action externe n'est exécutée.",
            permission="write",
            requires_approval=True,
            input_schema={
                "type": "object",
                "properties": {"incident_id": {"type": "string"}},
                "required": ["incident_id"],
            },
            handler=approve_incident,
        )
    )
    return registry
