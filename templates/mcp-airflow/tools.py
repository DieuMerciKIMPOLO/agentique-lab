"""Déclarations d'outils et garde d'approbation du template `mcp-airflow`.

Module **pur** (bibliothèque standard uniquement) : il décrit les outils
exposés par le serveur MCP et applique la politique d'accès, sans dépendre
du SDK MCP ni du réseau. `server.py` branche ces déclarations sur
FastMCP ; les tests de contrat exercent ce module directement.

Politique d'accès, calquée sur le serveur MCP du cœur (`mcp-server/`) :

- les outils de **lecture** sont libres ;
- les outils d'**écriture** (relance de tâche, pause de DAG) exigent une
  double garde : la variable d'environnement `AIRFLOW_MCP_ALLOW_WRITES`
  à `true` côté serveur **et** l'argument `confirm=true` à chaque appel.
  Sans les deux, l'appel est refusé avant tout contact avec Airflow.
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
        "airflow.list_failed_runs",
        "Liste les exécutions de DAG en échec (optionnellement pour un seul DAG).",
        "read",
    ),
    ToolSpec(
        "airflow.get_task_logs",
        "Récupère les journaux d'une tâche d'une exécution donnée.",
        "read",
    ),
    ToolSpec(
        "airflow.get_dag",
        "Décrit un DAG : planification, état de pause, dernières exécutions.",
        "read",
    ),
    ToolSpec(
        "airflow.retry_task",
        "Relance une tâche en échec (efface son instance pour réexécution). Écriture : approbation requise.",
        "write",
    ),
    ToolSpec(
        "airflow.pause_dag",
        "Met un DAG en pause ou le réactive. Écriture : approbation requise.",
        "write",
    ),
)

TOOLS_BY_NAME: dict[str, ToolSpec] = {tool.name: tool for tool in TOOLS}


class ApprovalRequired(RuntimeError):
    """Levée quand un outil d'écriture est appelé sans la double garde."""


class UnknownTool(RuntimeError):
    """Levée quand le nom d'outil n'existe pas dans les déclarations."""


class AirflowClientProtocol(Protocol):
    """Surface minimale du client Airflow consommée par le dispatcher."""

    def list_failed_runs(self, dag_id: str | None = None) -> Any: ...

    def get_task_logs(self, dag_id: str, run_id: str, task_id: str, try_number: int = 1) -> Any: ...

    def get_dag(self, dag_id: str) -> Any: ...

    def retry_task(self, dag_id: str, run_id: str, task_id: str) -> Any: ...

    def pause_dag(self, dag_id: str, paused: bool = True) -> Any: ...


def ensure_allowed(spec: ToolSpec, *, confirm: bool, allow_writes: bool) -> None:
    """Applique la double garde aux outils d'écriture."""
    if spec.access != "write":
        return
    if not allow_writes:
        raise ApprovalRequired(
            f"{spec.name} est un outil d'écriture : définir AIRFLOW_MCP_ALLOW_WRITES=true "
            "côté serveur pour l'autoriser."
        )
    if not confirm:
        raise ApprovalRequired(
            f"{spec.name} exige une approbation humaine explicite : rappeler avec confirm=true."
        )


def call_tool(
    client: AirflowClientProtocol,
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
