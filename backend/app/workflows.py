from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any, Protocol
from urllib.parse import quote

import httpx

from .config import Settings
from .observability import Observability, log_event

TERMINAL_STATUSES = {"COMPLETED", "FAILED", "CANCELED", "TERMINATED", "TIMED_OUT", "CONTINUED_AS_NEW"}


class WorkflowError(RuntimeError):
    """Erreur explicite et non sensible d'un fournisseur de workflows."""


@dataclass(frozen=True)
class WorkflowExecution:
    provider: str
    workflow_name: str
    execution_id: str
    status: str
    result: Any | None = None
    error: str | None = None
    fallback_used: bool = False
    fallback_reason: str | None = None
    raw_status: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "provider": self.provider,
            "workflow_name": self.workflow_name,
            "execution_id": self.execution_id,
            "status": self.status,
            "result": self.result,
            "error": self.error,
            "fallback_used": self.fallback_used,
            "fallback_reason": self.fallback_reason,
            "raw_status": self.raw_status or self.status,
            "metadata": self.metadata,
        }


class WorkflowProvider(Protocol):
    name: str

    async def start_incident(
        self, *, execution_id: str, correlation_id: str, payload: dict[str, Any]
    ) -> WorkflowExecution: ...

    async def get_execution(self, execution_id: str) -> WorkflowExecution: ...

    async def signal_approval(
        self, execution_id: str, *, approved: bool, comment: str, correlation_id: str
    ) -> WorkflowExecution: ...

    async def cancel_execution(self, execution_id: str, *, correlation_id: str) -> WorkflowExecution: ...


class LocalWorkflowProvider:
    """Adaptateur local déterministe : aucun réseau, aucune action externe.

    Il matérialise le même contrat que l'adaptateur Mistral afin que la démo
    et les tests restent utilisables sans compte ni clé. L'état fin est porté
    par le service métier ; ce fournisseur ne simule pas une durabilité.
    """

    name = "local"

    def __init__(self, workflow_name: str = "incident-analysis") -> None:
        self.workflow_name = workflow_name
        self.executions: dict[str, WorkflowExecution] = {}

    async def start_incident(
        self, *, execution_id: str, correlation_id: str, payload: dict[str, Any]
    ) -> WorkflowExecution:
        existing = self.executions.get(execution_id)
        if existing is not None:
            return existing
        execution = WorkflowExecution(
            provider=self.name,
            workflow_name=self.workflow_name,
            execution_id=execution_id,
            status="awaiting_approval",
            result={"incident": payload.get("incident"), "next_step": "human_approval"},
            metadata={"correlation_id": correlation_id, "durable": False},
        )
        self.executions[execution_id] = execution
        return execution

    async def get_execution(self, execution_id: str) -> WorkflowExecution:
        try:
            return self.executions[execution_id]
        except KeyError as exc:
            raise WorkflowError("Exécution workflow locale introuvable") from exc

    async def signal_approval(
        self, execution_id: str, *, approved: bool, comment: str, correlation_id: str
    ) -> WorkflowExecution:
        current = await self.get_execution(execution_id)
        if current.status in {"completed", "rejected", "cancelled"}:
            return current
        execution = WorkflowExecution(
            provider=self.name,
            workflow_name=current.workflow_name,
            execution_id=execution_id,
            status="completed" if approved else "rejected",
            result={
                **(current.result or {}),
                "approval": {"approved": approved, "comment": comment},
                "external_action_applied": False,
            },
            metadata={**current.metadata, "correlation_id": correlation_id},
        )
        self.executions[execution_id] = execution
        return execution

    async def cancel_execution(self, execution_id: str, *, correlation_id: str) -> WorkflowExecution:
        current = await self.get_execution(execution_id)
        if current.status in {"completed", "rejected", "cancelled"}:
            return current
        execution = WorkflowExecution(
            provider=self.name,
            workflow_name=current.workflow_name,
            execution_id=execution_id,
            status="cancelled",
            result=current.result,
            metadata={**current.metadata, "correlation_id": correlation_id},
        )
        self.executions[execution_id] = execution
        return execution


class MistralWorkflowProvider:
    """Client HTTP injectable pour l'API Mistral Workflows.

    Le workflow distant doit déjà être enregistré par un worker Mistral
    Workflows. Cet adaptateur démarre et pilote l'exécution ; il ne déploie
    pas le worker et n'applique aucun correctif externe.
    """

    name = "mistral"

    def __init__(
        self,
        settings: Settings,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        max_retries: int = 2,
        observability: Observability | None = None,
    ) -> None:
        self.settings = settings
        self.transport = transport
        self.max_retries = max(0, min(max_retries, 3))
        self.observability = observability

    def _headers(self, correlation_id: str | None = None) -> dict[str, str]:
        if not self.settings.mistral_api_key:
            raise WorkflowError("MISTRAL_API_KEY absente")
        headers = {
            "Authorization": f"Bearer {self.settings.mistral_api_key}",
            "Content-Type": "application/json",
        }
        if correlation_id:
            headers["X-Correlation-ID"] = correlation_id
        return headers

    async def _request(
        self,
        method: str,
        path: str,
        *,
        correlation_id: str | None = None,
        json_body: dict[str, Any] | None = None,
        idempotent: bool = False,
    ) -> dict[str, Any]:
        timeout = httpx.Timeout(self.settings.mistral_workflow_timeout_seconds)
        last_error: Exception | None = None
        async with httpx.AsyncClient(
            base_url=self.settings.mistral_base_url,
            headers=self._headers(correlation_id),
            timeout=timeout,
            transport=self.transport,
        ) as client:
            for attempt in range(self.max_retries + 1):
                try:
                    response = await client.request(method, path, json=json_body)
                    if idempotent and response.status_code in {429, 500, 502, 503, 504} and attempt < self.max_retries:
                        await asyncio.sleep(0.25 * (2**attempt))
                        continue
                    response.raise_for_status()
                    if not response.content:
                        return {}
                    data = response.json()
                    if not isinstance(data, dict):
                        raise WorkflowError("Réponse Mistral Workflows invalide")
                    return data
                except httpx.TimeoutException as exc:
                    last_error = exc
                    if idempotent and attempt < self.max_retries:
                        await asyncio.sleep(0.25 * (2**attempt))
                        continue
                    raise WorkflowError("Timeout Mistral Workflows") from exc
                except httpx.HTTPStatusError as exc:
                    raise WorkflowError(f"Erreur HTTP Mistral Workflows: {exc.response.status_code}") from exc
                except (httpx.TransportError, ValueError, WorkflowError) as exc:
                    last_error = exc
                    if idempotent and attempt < self.max_retries and isinstance(exc, httpx.TransportError):
                        await asyncio.sleep(0.25 * (2**attempt))
                        continue
                    break
        raise WorkflowError(f"Appel Mistral Workflows impossible: {type(last_error).__name__}") from last_error

    def _execution(self, data: dict[str, Any], fallback_execution_id: str) -> WorkflowExecution:
        raw_status = str(data.get("status") or "RUNNING").upper()
        status_map = {
            "RUNNING": "running",
            "RETRYING_AFTER_ERROR": "running",
            "COMPLETED": "completed",
            "FAILED": "failed",
            "CANCELED": "cancelled",
            "TERMINATED": "cancelled",
            "TIMED_OUT": "failed",
            "CONTINUED_AS_NEW": "running",
        }
        error = data.get("error")
        error_text: str | None = None
        if isinstance(error, dict):
            error_text = str(error.get("detail") or error.get("code") or "Erreur Mistral Workflows")
        elif error:
            error_text = "Erreur Mistral Workflows"
        return WorkflowExecution(
            provider=self.name,
            workflow_name=str(data.get("workflow_name") or self.settings.mistral_workflow_name),
            execution_id=str(data.get("execution_id") or fallback_execution_id),
            status=status_map.get(raw_status, "running"),
            result=data.get("result"),
            error=error_text,
            raw_status=raw_status,
            metadata={
                key: data[key]
                for key in ("root_execution_id", "run_id", "deployment_name", "start_time", "end_time")
                if data.get(key) is not None
            },
        )

    async def start_incident(
        self, *, execution_id: str, correlation_id: str, payload: dict[str, Any]
    ) -> WorkflowExecution:
        workflow_name = quote(self.settings.mistral_workflow_name, safe="")
        body: dict[str, Any] = {
            "input": payload,
            "execution_id": execution_id,
            "wait_for_result": False,
            "call_context": {"correlation_id": correlation_id, "source": "agentique-lab"},
            "custom_tracing_attributes": {"correlation_id": correlation_id},
        }
        if self.settings.mistral_workflow_deployment_name:
            body["deployment_name"] = self.settings.mistral_workflow_deployment_name
        # execution_id est fourni par l'appelant : un retry réseau peut être
        # rejoué sans créer volontairement une seconde identité d'exécution.
        data = await self._request(
            "POST",
            f"/workflows/{workflow_name}/execute",
            correlation_id=correlation_id,
            json_body=body,
            idempotent=True,
        )
        execution = self._execution(data, execution_id)
        log_event(
            "workflow.started",
            provider=self.name,
            workflow_name=execution.workflow_name,
            execution_id=execution.execution_id,
            status=execution.status,
        )
        return execution

    async def get_execution(self, execution_id: str) -> WorkflowExecution:
        data = await self._request("GET", f"/workflows/executions/{quote(execution_id, safe='')}", idempotent=True)
        return self._execution(data, execution_id)

    async def signal_approval(
        self, execution_id: str, *, approved: bool, comment: str, correlation_id: str
    ) -> WorkflowExecution:
        await self._request(
            "POST",
            f"/workflows/executions/{quote(execution_id, safe='')}/signals",
            correlation_id=correlation_id,
            json_body={
                "name": self.settings.mistral_workflow_approval_signal,
                "input": {"approved": approved, "comment": comment, "correlation_id": correlation_id},
                "call_context": {"correlation_id": correlation_id, "source": "agentique-lab"},
            },
        )
        return await self.get_execution(execution_id)

    async def cancel_execution(self, execution_id: str, *, correlation_id: str) -> WorkflowExecution:
        await self._request(
            "POST",
            f"/workflows/executions/{quote(execution_id, safe='')}/cancel",
            correlation_id=correlation_id,
            json_body={},
            idempotent=True,
        )
        return await self.get_execution(execution_id)
