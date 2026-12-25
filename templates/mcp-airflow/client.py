"""Client REST Airflow du template `mcp-airflow` (bibliothèque standard).

Consomme l'API stable d'Apache Airflow (`/api/v1`) en authentification
basique par défaut. Aucune dépendance externe : pour un usage avancé
(OAuth2, Kerberos), remplacer ce client par un client `httpx` maison —
le dispatcher de `tools.py` ne dépend que des méthodes ci-dessous.
"""

from __future__ import annotations

import base64
import json
import os
import urllib.parse
import urllib.request
from typing import Any


class AirflowError(RuntimeError):
    """Erreur propre remontée au client MCP quand Airflow échoue."""


class AirflowClient:
    def __init__(
        self,
        base_url: str | None = None,
        username: str | None = None,
        password: str | None = None,
    ) -> None:
        self._base = (base_url or os.getenv("AIRFLOW_API_URL", "http://localhost:8080")).rstrip("/")
        user = username if username is not None else os.getenv("AIRFLOW_USERNAME", "")
        secret = password if password is not None else os.getenv("AIRFLOW_PASSWORD", "")
        self._auth = base64.b64encode(f"{user}:{secret}".encode()).decode() if user else ""

    def _request(self, method: str, path: str, payload: dict[str, Any] | None = None) -> Any:
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        req = urllib.request.Request(f"{self._base}{path}", data=data, method=method)
        req.add_header("Content-Type", "application/json")
        if self._auth:
            req.add_header("Authorization", f"Basic {self._auth}")
        try:
            with urllib.request.urlopen(req, timeout=30) as response:  # noqa: S310 - URL opérateur
                body = response.read().decode("utf-8")
        except Exception as exc:  # urllib.error.HTTPError / URLError
            raise AirflowError(f"Airflow injoignable ou en erreur sur {method} {path} : {exc}") from exc
        return json.loads(body) if body else {}

    # -- lecture ---------------------------------------------------------
    def list_failed_runs(self, dag_id: str | None = None) -> Any:
        if dag_id:
            path = f"/api/v1/dags/{urllib.parse.quote(dag_id, safe='')}/dagRuns?state=failed&limit=50"
        else:
            path = "/api/v1/dagRuns?state=failed&limit=50"
        return self._request("GET", path)

    def get_task_logs(self, dag_id: str, run_id: str, task_id: str, try_number: int = 1) -> Any:
        quote = lambda value: urllib.parse.quote(str(value), safe="")  # noqa: E731
        path = (
            f"/api/v1/dags/{quote(dag_id)}/dagRuns/{quote(run_id)}"
            f"/taskInstances/{quote(task_id)}/logs/{int(try_number)}"
        )
        return self._request("GET", path)

    def get_dag(self, dag_id: str) -> Any:
        return self._request("GET", f"/api/v1/dags/{urllib.parse.quote(dag_id, safe='')}")

    # -- écriture (garde dans tools.py) -----------------------------------
    def retry_task(self, dag_id: str, run_id: str, task_id: str) -> Any:
        path = f"/api/v1/dags/{urllib.parse.quote(dag_id, safe='')}/clearTaskInstances"
        return self._request(
            "POST",
            path,
            {"dry_run": False, "only_failed": True, "task_ids": [task_id], "dag_run_id": run_id},
        )

    def pause_dag(self, dag_id: str, paused: bool = True) -> Any:
        path = f"/api/v1/dags/{urllib.parse.quote(dag_id, safe='')}"
        return self._request("PATCH", path, {"is_paused": bool(paused)})
