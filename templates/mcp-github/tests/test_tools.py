"""Tests de contrat du template `mcp-github` (aucun réseau, aucun SDK MCP).

Vérifie les déclarations d'outils et la double garde des actions
sensibles, sur le même patron que le template `mcp-airflow`.

Exécution : python3 -m unittest discover -s templates/mcp-github/tests
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools import TOOLS_BY_NAME, ApprovalRequired, UnknownTool, call_tool  # noqa: E402


class FakeGitHubClient:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def list_pull_requests(self, state: str = "open") -> list:
        self.calls.append(("list_pull_requests", {"state": state}))
        return []

    def get_pull_request(self, number: int) -> dict:
        self.calls.append(("get_pull_request", {"number": number}))
        return {"number": number}

    def list_issues(self, state: str = "open") -> list:
        self.calls.append(("list_issues", {"state": state}))
        return []

    def merge_pull_request(self, number: int) -> dict:
        self.calls.append(("merge_pull_request", {"number": number}))
        return {"merged": True}

    def close_issue(self, number: int) -> dict:
        self.calls.append(("close_issue", {"number": number}))
        return {"state": "closed"}


class McpGitHubContractTest(unittest.TestCase):
    def setUp(self) -> None:
        self.client = FakeGitHubClient()

    def test_expected_tools_are_declared(self) -> None:
        expected_read = {"github.list_pull_requests", "github.get_pull_request", "github.list_issues"}
        expected_write = {"github.merge_pull_request", "github.close_issue"}
        self.assertEqual(set(TOOLS_BY_NAME), expected_read | expected_write)
        for name in expected_read:
            self.assertEqual(TOOLS_BY_NAME[name].access, "read")
        for name in expected_write:
            self.assertEqual(TOOLS_BY_NAME[name].access, "write")

    def test_read_tool_is_free(self) -> None:
        result = call_tool(self.client, "github.get_pull_request", {"number": 19})
        self.assertEqual(result, {"number": 19})
        self.assertEqual(self.client.calls, [("get_pull_request", {"number": 19})])

    def test_sensitive_action_refused_without_server_optin(self) -> None:
        with self.assertRaises(ApprovalRequired):
            call_tool(self.client, "github.merge_pull_request", {"number": 19}, confirm=True, allow_writes=False)
        self.assertEqual(self.client.calls, [])

    def test_sensitive_action_refused_without_call_confirmation(self) -> None:
        with self.assertRaises(ApprovalRequired):
            call_tool(self.client, "github.close_issue", {"number": 7}, confirm=False, allow_writes=True)
        self.assertEqual(self.client.calls, [])

    def test_sensitive_action_passes_with_double_guard(self) -> None:
        result = call_tool(
            self.client, "github.merge_pull_request", {"number": 19}, confirm=True, allow_writes=True
        )
        self.assertEqual(result, {"merged": True})
        self.assertEqual(self.client.calls, [("merge_pull_request", {"number": 19})])

    def test_unknown_tool_is_rejected(self) -> None:
        with self.assertRaises(UnknownTool):
            call_tool(self.client, "github.delete_repository", {})


if __name__ == "__main__":
    unittest.main()
