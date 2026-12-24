from __future__ import annotations

import inspect
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal

if TYPE_CHECKING:
    from .observability import Observability

ToolHandler = Callable[[dict[str, Any]], Awaitable[Any] | Any]


class ApprovalRequired(PermissionError):
    pass


@dataclass(frozen=True)
class ToolDefinition:
    name: str
    description: str
    permission: Literal["read", "write"]
    requires_approval: bool
    input_schema: dict[str, Any]
    handler: ToolHandler

    def public_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "permission": self.permission,
            "requires_approval": self.requires_approval,
            "input_schema": self.input_schema,
        }


class ToolRegistry:
    """Registre d'outils inspiré de MCP.

    Ce n'est pas un serveur MCP officiel complet : il n'implémente ni le
    transport JSON-RPC MCP, ni la négociation de capacités. Il fournit le
    contrat métier (schémas, permissions, approbation, traces) qui pourra
    être exposé ensuite via le SDK MCP officiel.
    """

    def __init__(self, observability: Observability | None = None) -> None:
        self._tools: dict[str, ToolDefinition] = {}
        self.observability = observability

    def register(self, definition: ToolDefinition) -> None:
        self._tools[definition.name] = definition

    def list_tools(self) -> list[dict[str, Any]]:
        return [tool.public_dict() for tool in self._tools.values()]

    async def invoke(self, name: str, arguments: dict[str, Any], *, approved: bool = False) -> Any:
        import time

        started = time.perf_counter()
        tool = self._tools.get(name)
        label = name if tool else "unknown"
        status = "success"
        try:
            if tool is None:
                status = "not_found"
                raise KeyError(f"Outil inconnu: {name}")
            if tool.requires_approval and not approved:
                status = "approval_required"
                raise ApprovalRequired(f"Approbation humaine requise pour {name}")
            if self.observability:
                with self.observability.tracer.span("tool.invoke", **{"tool.name": name}):
                    result = tool.handler(arguments)
                    return await result if inspect.isawaitable(result) else result
            result = tool.handler(arguments)
            return await result if inspect.isawaitable(result) else result
        except Exception as exc:
            if status == "success":
                status = "error"
            if self.observability:
                self.observability.record_error("tool", type(exc).__name__, status)
            raise
        finally:
            if self.observability:
                labels = {"tool": label, "status": status}
                self.observability.metrics.inc("agentique_tool_calls_total", labels)
                self.observability.metrics.observe(
                    "agentique_tool_duration_seconds", time.perf_counter() - started, {"tool": label}
                )
