from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from app.config import Settings
from app.llm import LlmService
from app.services.incident_service import IncidentService
from app.services.incident_workflow_service import IncidentWorkflowService
from app.store import Store
from app.workflows import MistralWorkflowProvider, WorkflowError


def mistral_settings(**overrides: object) -> Settings:
    values = {
        "workflow_provider": "mistral",
        "mistral_api_key": "test-key",
        "mistral_workflow_name": "incident-analysis",
        "mistral_workflow_timeout_seconds": 5.0,
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


def test_mistral_workflow_start_uses_execution_id_and_correlation() -> None:
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["authorization"] = request.headers["authorization"]
        seen["correlation"] = request.headers["x-correlation-id"]
        seen["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "workflow_name": "incident-analysis",
                "execution_id": "agentique-test",
                "status": "RUNNING",
                "result": None,
                "error": None,
                "start_time": "2026-12-24T20:00:00Z",
                "end_time": None,
                "root_execution_id": "agentique-test",
            },
        )

    provider = MistralWorkflowProvider(mistral_settings(), transport=httpx.MockTransport(handler))
    execution = asyncio.run(
        provider.start_incident(
            execution_id="agentique-test",
            correlation_id="corr-test",
            payload={"incident": {"id": "incident_1"}, "requires_human_approval": True},
        )
    )

    assert execution.provider == "mistral"
    assert execution.status == "running"
    assert seen["path"] == "/v1/workflows/incident-analysis/execute"
    assert seen["authorization"] == "Bearer test-key"
    assert seen["correlation"] == "corr-test"
    body = seen["body"]
    assert isinstance(body, dict)
    assert body["execution_id"] == "agentique-test"
    assert body["wait_for_result"] is False
    assert body["call_context"]["correlation_id"] == "corr-test"


def test_mistral_workflow_signal_and_cancel() -> None:
    calls: list[tuple[str, dict[str, object]]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content) if request.content else {}
        calls.append((request.url.path, body))
        if request.method == "GET":
            return httpx.Response(
                200,
                json={
                    "workflow_name": "incident-analysis",
                    "execution_id": "exec-1",
                    "status": "CANCELED" if len(calls) > 2 else "RUNNING",
                    "result": None,
                    "error": None,
                    "start_time": "2026-12-24T20:00:00Z",
                    "end_time": None,
                    "root_execution_id": "exec-1",
                },
            )
        return httpx.Response(200, json={"message": "Signal accepted"})

    provider = MistralWorkflowProvider(mistral_settings(), transport=httpx.MockTransport(handler))
    approved = asyncio.run(provider.signal_approval("exec-1", approved=True, comment="OK", correlation_id="corr-1"))
    cancelled = asyncio.run(provider.cancel_execution("exec-1", correlation_id="corr-1"))

    assert approved.status == "running"
    assert calls[0][0] == "/v1/workflows/executions/exec-1/signals"
    assert calls[0][1]["name"] == "human_approval"
    assert calls[0][1]["input"]["approved"] is True
    assert cancelled.status == "cancelled"
    assert calls[2][0] == "/v1/workflows/executions/exec-1/cancel"


def test_mistral_workflow_http_error_is_explicit_without_secret() -> None:
    provider = MistralWorkflowProvider(
        mistral_settings(),
        transport=httpx.MockTransport(lambda request: httpx.Response(403, json={"detail": "forbidden"})),
    )
    with pytest.raises(WorkflowError, match="403") as exc_info:
        asyncio.run(provider.get_execution("exec-1"))
    assert "test-key" not in str(exc_info.value)


def test_mistral_workflow_timeout_is_explicit() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    provider = MistralWorkflowProvider(mistral_settings(), transport=httpx.MockTransport(handler), max_retries=0)
    with pytest.raises(WorkflowError, match="Timeout"):
        asyncio.run(provider.get_execution("exec-1"))


def test_incident_workflow_fallback_without_key_and_idempotence() -> None:
    settings = Settings(workflow_provider="mistral", mistral_api_key=None)
    store = Store()
    incidents = IncidentService(store, LlmService(settings))
    service = IncidentWorkflowService(settings, store, incidents)

    first = asyncio.run(
        service.start(
            title="OOM",
            logs="java.lang.OutOfMemoryError: Java heap space",
            idempotency_key="incident-42",
        )
    )
    second = asyncio.run(
        service.start(
            title="OOM",
            logs="java.lang.OutOfMemoryError: Java heap space",
            idempotency_key="incident-42",
        )
    )

    assert first["execution_id"] == second["execution_id"]
    assert first["provider"] == "local"
    assert first["fallback_used"] is True
    assert "MISTRAL_API_KEY" in first["fallback_reason"]
    assert first["status"] == "awaiting_approval"
    assert first["requires_human_approval"] is True
    assert first["external_action_applied"] is False
    assert len(store.incidents) == 1


def test_incident_workflow_local_approval_and_cancel() -> None:
    settings = Settings(workflow_provider="local")
    store = Store()
    incidents = IncidentService(store, LlmService(settings))
    service = IncidentWorkflowService(settings, store, incidents)

    started = asyncio.run(service.start(title="OOM", logs="java.lang.OutOfMemoryError"))
    approved = asyncio.run(service.decide(started["execution_id"], approved=True, comment="Validé"))
    assert approved is not None
    assert approved["status"] == "completed"
    assert approved["result"]["external_action_applied"] is False
    assert store.incidents[started["incident_id"]]["status"] == "approved"

    second = asyncio.run(service.start(title="OOM 2", logs="java.lang.OutOfMemoryError"))
    cancelled = asyncio.run(service.cancel(second["execution_id"]))
    assert cancelled is not None
    assert cancelled["status"] == "cancelled"
