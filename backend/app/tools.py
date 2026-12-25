from __future__ import annotations

import hashlib
import inspect
import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal

if TYPE_CHECKING:
    from .cache import MemoryCache, RedisCache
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

    Il fournit le contrat métier (schémas, permissions, approbation,
    traces). Depuis la v0.6.0, le serveur MCP officiel séparé
    (`mcp-server/`, SDK `mcp`) expose ce registre aux clients externes
    via l'API REST ; le registre lui-même ne parle pas le protocole MCP.
    """

    def __init__(
        self,
        observability: Observability | None = None,
        cache: MemoryCache | RedisCache | None = None,
        cache_enabled: bool = True,
        cache_ttl_seconds: int = 120,
    ) -> None:
        self._tools: dict[str, ToolDefinition] = {}
        self.observability = observability
        self.cache = cache
        self.cache_enabled = cache_enabled and cache is not None
        self.cache_ttl_seconds = cache_ttl_seconds

    def register(self, definition: ToolDefinition) -> None:
        self._tools[definition.name] = definition

    def list_tools(self) -> list[dict[str, Any]]:
        return [tool.public_dict() for tool in self._tools.values()]

    def _cache_key(self, name: str, arguments: dict[str, Any]) -> str:
        digest = hashlib.sha256(json.dumps(arguments, sort_keys=True, default=str).encode()).hexdigest()[:24]
        return f"tool:{name}:{digest}"

    def invalidate_cache(self, prefix: str = "tool:") -> int:
        """Invalidation explicite des résultats d'outils mis en cache."""
        if self.cache is None:
            return 0
        return self.cache.delete_prefix(prefix)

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
            # Cache : seuls les outils en lecture sans approbation sont
            # éligibles (résultats déterministes, sans effet de bord).
            cache_key = (
                self._cache_key(name, arguments)
                if self.cache_enabled and self.cache is not None and tool.permission == "read"
                else None
            )
            if cache_key is not None and self.cache is not None:
                cached = self.cache.get(cache_key)
                if cached is not None:
                    status = "cache_hit"
                    if self.observability:
                        self.observability.metrics.inc("agentique_cache_total", {"area": "tool", "status": "hit"})
                    return cached
                if self.observability:
                    self.observability.metrics.inc("agentique_cache_total", {"area": "tool", "status": "miss"})
            if self.observability:
                with self.observability.tracer.span("tool.invoke", **{"tool.name": name}):
                    result = tool.handler(arguments)
                    result = await result if inspect.isawaitable(result) else result
            else:
                result = tool.handler(arguments)
                result = await result if inspect.isawaitable(result) else result
            if cache_key is not None and self.cache is not None:
                self.cache.set(cache_key, result, ttl_seconds=self.cache_ttl_seconds)
            return result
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
