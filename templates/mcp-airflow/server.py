"""Serveur MCP Airflow — squelette autonome sur le patron de `mcp-server/`.

Processus séparé, construit sur le SDK Python officiel `mcp` (FastMCP).
Il expose l'API REST d'Apache Airflow à tout client MCP, **sans aucune
dépendance au cœur agentique-lab** : c'est un adaptateur produit, le cœur
reste agnostique.

Outils : lecture libre (`airflow.list_failed_runs`,
`airflow.get_task_logs`, `airflow.get_dag`) et écriture sous double
garde (`airflow.retry_task`, `airflow.pause_dag` : variable
`AIRFLOW_MCP_ALLOW_WRITES=true` côté serveur **et** argument
`confirm=true` à l'appel). Voir `tools.py` pour la politique complète.

Configuration (variables d'environnement) :
- `AIRFLOW_API_URL` (défaut `http://localhost:8080`) ;
- `AIRFLOW_USERNAME` / `AIRFLOW_PASSWORD` (authentification basique) ;
- `AIRFLOW_MCP_ALLOW_WRITES` : `true` pour autoriser les écritures
  (défaut `false`) ;
- `AIRFLOW_MCP_TRANSPORT` : `stdio` (défaut) ou `streamable-http` ;
- `AIRFLOW_MCP_HOST` / `AIRFLOW_MCP_PORT` (défaut `127.0.0.1:8002`).
"""

from __future__ import annotations

import os
from typing import Any

from mcp.server.fastmcp import FastMCP

from client import AirflowClient
from tools import call_tool

ALLOW_WRITES = os.getenv("AIRFLOW_MCP_ALLOW_WRITES", "false").strip().lower() in {"1", "true", "yes"}
TRANSPORT = os.getenv("AIRFLOW_MCP_TRANSPORT", "stdio").strip().lower()

mcp = FastMCP(
    "mcp-airflow-template",
    host=os.getenv("AIRFLOW_MCP_HOST", "127.0.0.1"),
    port=int(os.getenv("AIRFLOW_MCP_PORT", "8002")),
)
_client = AirflowClient()


def _call(name: str, arguments: dict[str, Any], confirm: bool = False) -> Any:
    return call_tool(_client, name, arguments, confirm=confirm, allow_writes=ALLOW_WRITES)


@mcp.tool(name="airflow.list_failed_runs")
def list_failed_runs(dag_id: str | None = None) -> Any:
    """Liste les exécutions de DAG en échec."""
    return _call("airflow.list_failed_runs", {"dag_id": dag_id})


@mcp.tool(name="airflow.get_task_logs")
def get_task_logs(dag_id: str, run_id: str, task_id: str, try_number: int = 1) -> Any:
    """Récupère les journaux d'une tâche."""
    return _call(
        "airflow.get_task_logs",
        {"dag_id": dag_id, "run_id": run_id, "task_id": task_id, "try_number": try_number},
    )


@mcp.tool(name="airflow.get_dag")
def get_dag(dag_id: str) -> Any:
    """Décrit un DAG."""
    return _call("airflow.get_dag", {"dag_id": dag_id})


@mcp.tool(name="airflow.retry_task")
def retry_task(dag_id: str, run_id: str, task_id: str, confirm: bool = False) -> Any:
    """Relance une tâche en échec. Écriture : double garde (voir tools.py)."""
    return _call(
        "airflow.retry_task",
        {"dag_id": dag_id, "run_id": run_id, "task_id": task_id},
        confirm=confirm,
    )


@mcp.tool(name="airflow.pause_dag")
def pause_dag(dag_id: str, paused: bool = True, confirm: bool = False) -> Any:
    """Met un DAG en pause ou le réactive. Écriture : double garde."""
    return _call("airflow.pause_dag", {"dag_id": dag_id, "paused": paused}, confirm=confirm)


if __name__ == "__main__":
    mcp.run(transport="streamable-http" if TRANSPORT == "streamable-http" else "stdio")
