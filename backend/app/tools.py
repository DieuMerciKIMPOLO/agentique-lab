from __future__ import annotations

import inspect
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Literal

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

    def __init__(self) -> None:
        self._tools: dict[str, ToolDefinition] = {}

    def register(self, definition: ToolDefinition) -> None:
        self._tools[definition.name] = definition

    def list_tools(self) -> list[dict[str, Any]]:
        return [tool.public_dict() for tool in self._tools.values()]

    async def invoke(self, name: str, arguments: dict[str, Any], *, approved: bool = False) -> Any:
        tool = self._tools.get(name)
        if tool is None:
            raise KeyError(f"Outil inconnu: {name}")
        if tool.requires_approval and not approved:
            raise ApprovalRequired(f"Approbation humaine requise pour {name}")
        result = tool.handler(arguments)
        if inspect.isawaitable(result):
            return await result
        return result
