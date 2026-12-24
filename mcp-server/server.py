"""Serveur MCP officiel d'agentique-lab (v0.6.0).

Processus séparé, construit sur le SDK Python officiel `mcp`
(`FastMCP`). Il expose le registre d'outils du backend à tout client
MCP (Claude Code, inspecteur MCP, autre agent…) en consommant l'API
REST du backend : le cœur reste agnostique, aucune API existante n'est
modifiée.

Outils exposés :

- lecture : `rag_search`, `incident_analyze`, `tasks_list`, `task_get`,
  `tools_list` ;
- action : `task_submit` (soumet une tâche à l'orchestrateur) ;
- sensible : `incident_approve_fix` applique la décision d'approbation
  d'un correctif. Double garde : la variable
  `AGENTIQUE_MCP_ALLOW_APPROVALS=true` côté serveur **et** l'argument
  `confirm=true` à chaque appel. Sans les deux, l'outil refuse.

Authentification : le jeton JWT du backend (`AGENTIQUE_API_TOKEN`) est
transmis en `Authorization: Bearer …` à chaque appel REST, aligné sur
l'authentification existante (`AUTH_REQUIRED`). Sans jeton, le serveur
fonctionne contre un backend en mode local (auth désactivée).

Configuration (variables d'environnement) :
- `AGENTIQUE_API_URL` (défaut `http://localhost:8000`) ;
- `AGENTIQUE_API_TOKEN` (JWT, optionnel) ;
- `AGENTIQUE_MCP_TRANSPORT` : `stdio` (défaut) ou `streamable-http` ;
- `AGENTIQUE_MCP_HOST` / `AGENTIQUE_MCP_PORT` (défaut `127.0.0.1:8001`) ;
- `AGENTIQUE_MCP_ALLOW_APPROVALS` : `true` pour autoriser l'outil
  sensible (défaut `false`).

Voir le README de ce dossier pour la connexion depuis un client MCP.
"""

from __future__ import annotations

import os
from typing import Any

import httpx
from mcp.server.fastmcp import FastMCP

API_URL = os.getenv("AGENTIQUE_API_URL", "http://localhost:8000").rstrip("/")
API_TOKEN = os.getenv("AGENTIQUE_API_TOKEN") or None
ALLOW_APPROVALS = os.getenv("AGENTIQUE_MCP_ALLOW_APPROVALS", "false").strip().lower() in {"1", "true", "yes"}
REQUEST_TIMEOUT_SECONDS = float(os.getenv("AGENTIQUE_MCP_TIMEOUT_SECONDS", "30"))


class BackendError(RuntimeError):
    """Erreur propre remontée au client MCP quand le backend échoue."""


def _headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {API_TOKEN}"} if API_TOKEN else {}


def _request(method: str, path: str, **kwargs: Any) -> Any:
    try:
        # trust_env=False : le backend est joint directement, sans tenir
        # compte des variables de proxy de l'environnement (un MCP local
        # ne doit pas dépendre d'un proxy d'entreprise ni être cassé par
        # un NO_PROXY exotique).
        client = httpx.Client(base_url=API_URL, headers=_headers(), timeout=REQUEST_TIMEOUT_SECONDS, trust_env=False)
        with client:
            response = client.request(method, path, **kwargs)
    except httpx.HTTPError as exc:
        raise BackendError(f"Backend injoignable ({API_URL}) : {exc}") from exc
    if response.status_code >= 400:
        detail = (
            response.json().get("detail", response.text)
            if response.headers.get("content-type", "").startswith("application/json")
            else response.text
        )
        raise BackendError(f"Backend {response.status_code} sur {path} : {detail}")
    return response.json()


def _invoke_tool(name: str, arguments: dict[str, Any], approved: bool = False) -> Any:
    body = _request("POST", f"/api/tools/{name}/invoke", json={"arguments": arguments, "approved": approved})
    return body["result"]


mcp = FastMCP(
    "agentique-lab",
    instructions=(
        "Outils d'agentique-lab : analyse d'incidents data, recherche RAG avec citations "
        "et tâches d'orchestration. Les actions sensibles exigent une approbation humaine."
    ),
    host=os.getenv("AGENTIQUE_MCP_HOST", "127.0.0.1"),
    port=int(os.getenv("AGENTIQUE_MCP_PORT", "8001")),
)


@mcp.tool()
def tools_list() -> Any:
    """Liste les outils du registre agentique-lab (schémas, permissions, approbations)."""
    return _request("GET", "/api/tools")


@mcp.tool()
def rag_search(query: str, limit: int = 5) -> Any:
    """Recherche documentaire RAG avec citations et provenance (lecture)."""
    return _invoke_tool("rag.search", {"query": query, "limit": limit})


@mcp.tool()
def incident_analyze(logs: str, title: str = "Incident data") -> Any:
    """Analyse déterministe de logs data : diagnostic et correctif proposé (lecture, rien n'est appliqué)."""
    return _invoke_tool("incident.analyze", {"title": title, "logs": logs})


@mcp.tool()
def tasks_list(session_id: str | None = None) -> Any:
    """Liste les tâches de l'orchestrateur, éventuellement filtrées par session (lecture)."""
    params = {"session_id": session_id} if session_id else {}
    return _request("GET", "/api/tasks", params=params)


@mcp.tool()
def task_get(task_id: str) -> Any:
    """Consulte une tâche de l'orchestrateur par son identifiant (lecture)."""
    return _request("GET", f"/api/tasks/{task_id}")


@mcp.tool()
def task_submit(task_type: str, payload: dict[str, Any] | None = None, session_id: str | None = None) -> Any:
    """Soumet une tâche à l'orchestrateur (types : demo_long, incident_analysis, rag_search, rag_answer)."""
    body = {"type": task_type, "payload": payload or {}, "session_id": session_id}
    return _request("POST", "/api/tasks", json=body)


@mcp.tool()
def incident_approve_fix(incident_id: str, confirm: bool = False) -> Any:
    """Approuve le correctif d'un incident (SENSIBLE : aucune action externe n'est exécutée).

    Exige AGENTIQUE_MCP_ALLOW_APPROVALS=true côté serveur MCP et
    confirm=true à l'appel ; à défaut, l'outil refuse sans rien envoyer.
    """
    if not ALLOW_APPROVALS:
        raise BackendError(
            "Approbations désactivées sur ce serveur MCP (AGENTIQUE_MCP_ALLOW_APPROVALS != true) : "
            "approuvez depuis l'interface agentique-lab ou activez explicitement la variable."
        )
    if not confirm:
        raise BackendError("Approbation sensible : repassez l'appel avec confirm=true pour confirmer la décision.")
    return _invoke_tool("incident.approve_fix", {"incident_id": incident_id}, approved=True)


def main() -> None:
    transport = os.getenv("AGENTIQUE_MCP_TRANSPORT", "stdio").strip().lower()
    if transport not in {"stdio", "streamable-http"}:
        raise SystemExit(f"AGENTIQUE_MCP_TRANSPORT inconnu : {transport!r} (stdio ou streamable-http)")
    mcp.run(transport=transport)  # type: ignore[arg-type]


if __name__ == "__main__":
    main()
