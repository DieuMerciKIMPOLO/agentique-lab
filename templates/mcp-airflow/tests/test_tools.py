"""Tests de contrat du template `mcp-airflow` (aucun réseau, aucun SDK MCP).

Vérifie les déclarations d'outils attendues par le cahier des charges et
la double garde des écritures : refus sans opt-in serveur, refus sans
confirmation d'appel, passage avec les deux.

Exécution : python3 -m unittest discover -s templates/mcp-airflow/tests
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools import TOOLS_BY_NAME, ApprovalRequired, UnknownTool, call_tool  # noqa: E402


class FakeAirflowClient:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def list_failed_runs(self, dag_id: str | None = None) -> dict:
        self.calls.append(("list_failed_runs", {"dag_id": dag_id}))
        return {"dag_runs": []}

    def get_task_logs(self, **kwargs: Any) -> str:
        self.calls.append(("get_task_logs", kwargs))
        return "log factice"

    def get_dag(self, dag_id: str) -> dict:
        self.calls.append(("get_dag", {"dag_id": dag_id}))
        return {"dag_id": dag_id}

    def retry_task(self, **kwargs: Any) -> dict:
        self.calls.append(("retry_task", kwargs))
        return {"task_instances": []}

    def pause_dag(self, **kwargs: Any) -> dict:
        self.calls.append(("pause_dag", kwargs))
        return {"is_paused": True}


class McpAirflowContractTest(unittest.TestCase):
    def setUp(self) -> None:
        self.client = FakeAirflowClient()

    def test_expected_tools_are_declared(self) -> None:
        expected_read = {"airflow.list_failed_runs", "airflow.get_task_logs", "airflow.get_dag"}
        expected_write = {"airflow.retry_task", "airflow.pause_dag"}
        self.assertEqual(set(TOOLS_BY_NAME), expected_read | expected_write)
        for name in expected_read:
            self.assertEqual(TOOLS_BY_NAME[name].access, "read")
        for name in expected_write:
            self.assertEqual(TOOLS_BY_NAME[name].access, "write")

    def test_read_tool_is_free(self) -> None:
        result = call_tool(self.client, "airflow.list_failed_runs", {"dag_id": "etl_quotidien"})
        self.assertEqual(result, {"dag_runs": []})
        self.assertEqual(self.client.calls, [("list_failed_runs", {"dag_id": "etl_quotidien"})])

    def test_write_tool_refused_without_server_optin(self) -> None:
        with self.assertRaises(ApprovalRequired):
            call_tool(
                self.client,
                "airflow.retry_task",
                {"dag_id": "d", "run_id": "r", "task_id": "t"},
                confirm=True,
                allow_writes=False,
            )
        self.assertEqual(self.client.calls, [])

    def test_write_tool_refused_without_call_confirmation(self) -> None:
        with self.assertRaises(ApprovalRequired):
            call_tool(
                self.client,
                "airflow.pause_dag",
                {"dag_id": "d", "paused": True},
                confirm=False,
                allow_writes=True,
            )
        self.assertEqual(self.client.calls, [])

    def test_write_tool_passes_with_double_guard(self) -> None:
        result = call_tool(
            self.client,
            "airflow.pause_dag",
            {"dag_id": "etl_quotidien", "paused": True},
            confirm=True,
            allow_writes=True,
        )
        self.assertEqual(result, {"is_paused": True})
        self.assertEqual(self.client.calls, [("pause_dag", {"dag_id": "etl_quotidien", "paused": True})])

    def test_unknown_tool_is_rejected(self) -> None:
        with self.assertRaises(UnknownTool):
            call_tool(self.client, "airflow.drop_everything", {})


if __name__ == "__main__":
    unittest.main()
