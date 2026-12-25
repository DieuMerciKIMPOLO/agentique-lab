"""Template `langgraph-incident` — analyse d'incidents en graphe LangGraph.

Adaptateur **optionnel et externe** : le cœur agentique-lab expose déjà
l'analyse d'incidents par son API REST ; ce graphe l'orchestre avec des
états explicites et un nœud d'approbation humaine, pour les équipes qui
veulent une orchestration LangGraph plutôt que l'orchestrateur intégré.

Graphe :

    START → analyze → human_approval → record_decision → END

- `analyze` : appelle `POST /api/incidents/analyze` du cœur
  (titre + journaux) et range l'incident diagnostiqué dans l'état ;
- `human_approval` : interrompt le graphe (`interrupt`) jusqu'à la
  décision d'un humain — rien ne continue sans elle ;
- `record_decision` : transmet la décision au cœur
  (`POST /api/incidents/{id}/approval`). Comme dans le cœur,
  l'approbation enregistre une décision, elle n'applique **aucune**
  action externe.

Configuration par l'environnement : `AGENTIQUE_API_URL` (défaut
`http://localhost:8000`), `AGENTIQUE_API_TOKEN` (JWT si le cœur exige
l'authentification).
"""

from __future__ import annotations

import os
from typing import Any, TypedDict

import httpx
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

API_URL = os.getenv("AGENTIQUE_API_URL", "http://localhost:8000").rstrip("/")
API_TOKEN = os.getenv("AGENTIQUE_API_TOKEN", "")


class IncidentState(TypedDict, total=False):
    title: str
    logs: str
    incident: dict[str, Any]
    decision: dict[str, Any]
    status: str


def _headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {API_TOKEN}"} if API_TOKEN else {}


def analyze(state: IncidentState) -> IncidentState:
    """Nœud d'analyse : délègue le diagnostic au cœur."""
    with httpx.Client(base_url=API_URL, headers=_headers(), timeout=30, trust_env=False) as client:
        response = client.post(
            "/api/incidents/analyze",
            json={"title": state["title"], "logs": state["logs"], "enrich_with_llm": False},
        )
        response.raise_for_status()
    return {"incident": response.json(), "status": "awaiting_approval"}


def human_approval(state: IncidentState) -> IncidentState:
    """Nœud d'approbation : suspend le graphe jusqu'à décision humaine."""
    decision = interrupt(
        {
            "incident_id": state["incident"]["id"],
            "diagnosis": state["incident"].get("diagnosis"),
            "proposed_fix": state["incident"].get("proposed_fix"),
            "question": "Approuver ce correctif ? Répondre avec {'approved': true|false, 'comment': '…'}.",
        }
    )
    return {"decision": decision, "status": "approved" if decision.get("approved") else "rejected"}


def record_decision(state: IncidentState) -> IncidentState:
    """Nœud final : enregistre la décision dans le cœur."""
    incident_id = state["incident"]["id"]
    with httpx.Client(base_url=API_URL, headers=_headers(), timeout=30, trust_env=False) as client:
        response = client.post(
            f"/api/incidents/{incident_id}/approval",
            json={"approved": bool(state["decision"].get("approved")), "comment": state["decision"].get("comment", "")},
        )
        response.raise_for_status()
    return {"status": state["status"]}


def build_graph(checkpointer: Any | None = None) -> Any:
    """Construit et compile le graphe (point d'entrée du template)."""
    builder = StateGraph(IncidentState)
    builder.add_node("analyze", analyze)
    builder.add_node("human_approval", human_approval)
    builder.add_node("record_decision", record_decision)
    builder.add_edge(START, "analyze")
    builder.add_edge("analyze", "human_approval")
    builder.add_edge("human_approval", "record_decision")
    builder.add_edge("record_decision", END)
    return builder.compile(checkpointer=checkpointer or MemorySaver())


if __name__ == "__main__":  # démonstration minimale, à adapter
    graph = build_graph()
    config = {"configurable": {"thread_id": "incident-demo-1"}}
    result = graph.invoke(
        {"title": "Exemple", "logs": "ExecutorLostFailure: mémoire insuffisante"},
        config=config,
    )
    print(result)
