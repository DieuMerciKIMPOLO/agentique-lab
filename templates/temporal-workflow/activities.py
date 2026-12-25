"""Activités Temporal du template `temporal-workflow`.

Les activités sont le seul endroit où le code touche au monde réel :
elles appellent l'API REST du cœur agentique-lab (analyse d'incident,
enregistrement de la décision). Le workflow (`workflow.py`) ne fait
que les orchestrer, de façon déterministe et rejouable.

Configuration par l'environnement : `AGENTIQUE_API_URL` (défaut
`http://localhost:8000`), `AGENTIQUE_API_TOKEN` (JWT si le cœur exige
l'authentification).
"""

from __future__ import annotations

import os
from typing import Any

import httpx
from temporalio import activity

API_URL = os.getenv("AGENTIQUE_API_URL", "http://localhost:8000").rstrip("/")
API_TOKEN = os.getenv("AGENTIQUE_API_TOKEN", "")


def _headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {API_TOKEN}"} if API_TOKEN else {}


def _client() -> httpx.Client:
    return httpx.Client(base_url=API_URL, headers=_headers(), timeout=30, trust_env=False)


@activity.defn
async def analyze_incident(payload: dict[str, Any]) -> dict[str, Any]:
    """Demande le diagnostic au cœur (`POST /api/incidents/analyze`)."""
    with _client() as client:
        response = client.post(
            "/api/incidents/analyze",
            json={"title": payload["title"], "logs": payload["logs"], "enrich_with_llm": False},
        )
        response.raise_for_status()
    return response.json()


@activity.defn
async def record_decision(payload: dict[str, Any]) -> dict[str, Any]:
    """Enregistre la décision humaine dans le cœur.

    Comme dans le cœur, l'approbation constate une décision : elle
    n'applique aucune action externe.
    """
    incident_id = payload["incident_id"]
    with _client() as client:
        response = client.post(
            f"/api/incidents/{incident_id}/approval",
            json={"approved": bool(payload.get("approved")), "comment": payload.get("comment", "")},
        )
        response.raise_for_status()
    return response.json()
