"""Déclarations d'outils et garde d'approbation du template `mcp-github`.

Module **pur** (bibliothèque standard uniquement), sur le même patron
que le serveur MCP du cœur (`mcp-server/`) et le template `mcp-airflow` :

- les outils de **lecture** sont libres ;
- les actions **sensibles** (fusion de pull request, fermeture d'issue)
  exigent une double garde : `GITHUB_MCP_ALLOW_WRITES=true` côté
  serveur **et** `confirm=true` à chaque appel.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    access: str  # "read" | "write"


TOOLS: tuple[ToolSpec, ...] = (
    ToolSpec(
        "github.list_pull_requests",
        "Liste les pull requests du dépôt configuré (filtrable par état).",
        "read",
    ),
    ToolSpec(
        "github.get_pull_request",
        "Détaille une pull request par son numéro.",
        "read",
    ),
    ToolSpec(
        "github.list_issues",
        "Liste les issues du dépôt configuré (filtrable par état).",
        "read",
    ),
    ToolSpec(
        "github.merge_pull_request",
        "Fusionne une pull request. Action sensible : approbation requise.",
        "write",
    ),
    ToolSpec(
        "github.close_issue",
        "Ferme une issue. Action sensible : approbation requise.",
        "write",
    ),
)

TOOLS_BY_NAME: dict[str, ToolSpec] = {tool.name: tool for tool in TOOLS}


class ApprovalRequired(RuntimeError):
    """Levée quand une action sensible est appelée sans la double garde."""


class UnknownTool(RuntimeError):
    """Levée quand le nom d'outil n'existe pas dans les déclarations."""


class GitHubClientProtocol(Protocol):
    """Surface minimale du client GitHub consommée par le dispatcher."""

    def list_pull_requests(self, state: str = "open") -> Any: ...

    def get_pull_request(self, number: int) -> Any: ...

    def list_issues(self, state: str = "open") -> Any: ...

    def merge_pull_request(self, number: int) -> Any: ...

    def close_issue(self, number: int) -> Any: ...


def ensure_allowed(spec: ToolSpec, *, confirm: bool, allow_writes: bool) -> None:
    """Applique la double garde aux actions sensibles."""
    if spec.access != "write":
        return
    if not allow_writes:
        raise ApprovalRequired(
            f"{spec.name} est une action sensible : définir GITHUB_MCP_ALLOW_WRITES=true "
            "côté serveur pour l'autoriser."
        )
    if not confirm:
        raise ApprovalRequired(
            f"{spec.name} exige une approbation humaine explicite : rappeler avec confirm=true."
        )


def call_tool(
    client: GitHubClientProtocol,
    name: str,
    arguments: dict[str, Any] | None = None,
    *,
    confirm: bool = False,
    allow_writes: bool = False,
) -> Any:
    """Point d'entrée unique : garde d'abord, appel au client ensuite."""
    spec = TOOLS_BY_NAME.get(name)
    if spec is None:
        raise UnknownTool(f"Outil inconnu : {name}")
    ensure_allowed(spec, confirm=confirm, allow_writes=allow_writes)
    args = dict(arguments or {})
    method = getattr(client, name.split(".", 1)[1])
    return method(**args)
