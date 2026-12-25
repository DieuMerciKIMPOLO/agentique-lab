"""Serveur MCP officiel : protocole réel (transport mémoire du SDK) et
garde d'approbation, backend remplacé par un faux déterministe."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import pytest
from mcp.shared.memory import create_connected_server_and_client_session

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import server  # noqa: E402


def fake_backend(monkeypatch: pytest.MonkeyPatch) -> dict:
    calls: dict = {"invocations": []}

    def fake_request(method: str, path: str, **kwargs):
        if path == "/api/tools":
            return [{"name": "rag.search"}]
        if path == "/api/tasks":
            return [{"id": "task_1", "status": "succeeded"}]
        if path.startswith("/api/tasks/"):
            return {"id": "task_1", "status": "succeeded"}
        raise AssertionError(f"Requête inattendue : {method} {path}")

    def fake_invoke(name: str, arguments: dict, approved: bool = False):
        calls["invocations"].append((name, arguments, approved))
        return {"tool": name, "approved": approved, "echo": arguments}

    monkeypatch.setattr(server, "_request", fake_request)
    monkeypatch.setattr(server, "_invoke_tool", fake_invoke)
    return calls


def test_tools_are_exposed_over_mcp_protocol(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_backend(monkeypatch)

    async def scenario() -> None:
        async with create_connected_server_and_client_session(server.mcp._mcp_server) as client:
            tools = await client.list_tools()
            names = {tool.name for tool in tools.tools}
            assert {
                "tools_list",
                "rag_search",
                "incident_analyze",
                "tasks_list",
                "task_get",
                "task_submit",
                "incident_approve_fix",
            } <= names
            result = await client.call_tool("rag_search", {"query": "harness", "limit": 3})
            assert not result.isError
            assert "rag.search" in result.content[0].text

    asyncio.run(scenario())


def test_approval_gate_requires_server_opt_in(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = fake_backend(monkeypatch)
    monkeypatch.setattr(server, "ALLOW_APPROVALS", False)
    with pytest.raises(server.BackendError, match="désactivées"):
        server.incident_approve_fix("incident_1", confirm=True)
    assert calls["invocations"] == []


def test_approval_gate_requires_explicit_confirmation(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = fake_backend(monkeypatch)
    monkeypatch.setattr(server, "ALLOW_APPROVALS", True)
    with pytest.raises(server.BackendError, match="confirm=true"):
        server.incident_approve_fix("incident_1", confirm=False)
    result = server.incident_approve_fix("incident_1", confirm=True)
    assert result["approved"] is True
    assert calls["invocations"] == [("incident.approve_fix", {"incident_id": "incident_1"}, True)]


def test_backend_errors_are_clean(monkeypatch: pytest.MonkeyPatch) -> None:
    def failing_request(method: str, path: str, **kwargs):
        raise server.BackendError("Backend 401 sur /api/tasks : Authentification requise")

    monkeypatch.setattr(server, "_request", failing_request)
    with pytest.raises(server.BackendError, match="401"):
        server.tasks_list()
