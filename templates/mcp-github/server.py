"""Serveur MCP GitHub — squelette autonome sur le patron de `mcp-server/`.

Processus séparé, construit sur le SDK Python officiel `mcp` (FastMCP).
Il expose un dépôt GitHub à tout client MCP, **sans aucune dépendance
au cœur agentique-lab** : c'est un adaptateur produit optionnel.

Outils : lecture libre (`github.list_pull_requests`,
`github.get_pull_request`, `github.list_issues`) et actions sensibles
sous double garde (`github.merge_pull_request`, `github.close_issue` :
variable `GITHUB_MCP_ALLOW_WRITES=true` côté serveur **et** argument
`confirm=true` à l'appel). Voir `tools.py` pour la politique complète.

Configuration (variables d'environnement) :
- `GITHUB_REPO` : `proprietaire/depot` (obligatoire) ;
- `GITHUB_TOKEN` : jeton d'accès (portées minimales, voir README) ;
- `GITHUB_API_URL` (défaut `https://api.github.com`, pour GitHub
  Enterprise : `https://hôte/api/v3`) ;
- `GITHUB_MCP_ALLOW_WRITES` : `true` pour autoriser les actions
  sensibles (défaut `false`) ;
- `GITHUB_MCP_TRANSPORT` : `stdio` (défaut) ou `streamable-http` ;
- `GITHUB_MCP_HOST` / `GITHUB_MCP_PORT` (défaut `127.0.0.1:8003`).
"""

from __future__ import annotations

import os
from typing import Any

from mcp.server.fastmcp import FastMCP

from client import GitHubClient
from tools import call_tool

ALLOW_WRITES = os.getenv("GITHUB_MCP_ALLOW_WRITES", "false").strip().lower() in {"1", "true", "yes"}
TRANSPORT = os.getenv("GITHUB_MCP_TRANSPORT", "stdio").strip().lower()

mcp = FastMCP(
    "mcp-github-template",
    host=os.getenv("GITHUB_MCP_HOST", "127.0.0.1"),
    port=int(os.getenv("GITHUB_MCP_PORT", "8003")),
)
_client = GitHubClient()


def _call(name: str, arguments: dict[str, Any], confirm: bool = False) -> Any:
    return call_tool(_client, name, arguments, confirm=confirm, allow_writes=ALLOW_WRITES)


@mcp.tool(name="github.list_pull_requests")
def list_pull_requests(state: str = "open") -> Any:
    """Liste les pull requests du dépôt configuré."""
    return _call("github.list_pull_requests", {"state": state})


@mcp.tool(name="github.get_pull_request")
def get_pull_request(number: int) -> Any:
    """Détaille une pull request."""
    return _call("github.get_pull_request", {"number": number})


@mcp.tool(name="github.list_issues")
def list_issues(state: str = "open") -> Any:
    """Liste les issues du dépôt configuré."""
    return _call("github.list_issues", {"state": state})


@mcp.tool(name="github.merge_pull_request")
def merge_pull_request(number: int, confirm: bool = False) -> Any:
    """Fusionne une pull request. Action sensible : double garde."""
    return _call("github.merge_pull_request", {"number": number}, confirm=confirm)


@mcp.tool(name="github.close_issue")
def close_issue(number: int, confirm: bool = False) -> Any:
    """Ferme une issue. Action sensible : double garde."""
    return _call("github.close_issue", {"number": number}, confirm=confirm)


if __name__ == "__main__":
    mcp.run(transport="streamable-http" if TRANSPORT == "streamable-http" else "stdio")
