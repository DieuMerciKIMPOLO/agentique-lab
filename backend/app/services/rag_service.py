from __future__ import annotations

import hashlib
from typing import TYPE_CHECKING, Any

from ..llm import LlmService
from ..observability import Observability
from ..rag import RagIndex
from ..store import current_tenant

if TYPE_CHECKING:
    from ..cache import MemoryCache, RedisCache


class RagService:
    """Recherche documentaire et synthèse strictement sourcée.

    La recherche est filtrée par l'organisation du tenant courant
    (contexte de requête ou de tâche) et peut être servie par le cache :
    la clé contient la version de l'index, donc tout ajout de document
    invalide naturellement les réponses mises en cache.
    """

    def __init__(
        self,
        index: RagIndex,
        llm: LlmService,
        observability: Observability | None = None,
        cache: MemoryCache | RedisCache | None = None,
        cache_enabled: bool = True,
        cache_ttl_seconds: int = 120,
    ) -> None:
        self.index = index
        self.llm = llm
        self.observability = observability
        self.cache = cache
        self.cache_enabled = cache_enabled and cache is not None
        self.cache_ttl_seconds = cache_ttl_seconds

    @staticmethod
    def _organization_id(explicit: str | None) -> str | None:
        if explicit is not None:
            return explicit
        tenant = current_tenant.get()
        return tenant.get("organization_id") if tenant else None

    def _cache_key(self, query: str, limit: int, organization_id: str | None) -> str:
        digest = hashlib.sha256(f"{query}\x00{limit}".encode()).hexdigest()[:24]
        return f"rag:search:{organization_id or 'all'}:v{self.index.version}:{digest}"

    def search(self, query: str, limit: int = 5, organization_id: str | None = None) -> list[dict[str, Any]]:
        organization_id = self._organization_id(organization_id)
        key = self._cache_key(query, limit, organization_id) if self.cache_enabled else None
        if key is not None and self.cache is not None:
            cached = self.cache.get(key)
            if cached is not None:
                if self.observability:
                    self.observability.metrics.inc("agentique_cache_total", {"area": "rag", "status": "hit"})
                return cached
            if self.observability:
                self.observability.metrics.inc("agentique_cache_total", {"area": "rag", "status": "miss"})
        if self.observability:
            with self.observability.tracer.span("rag.search", **{"rag.limit": limit}):
                results = self.index.search(query, limit, organization_id)
        else:
            results = self.index.search(query, limit, organization_id)
        if key is not None and self.cache is not None:
            self.cache.set(key, results, ttl_seconds=self.cache_ttl_seconds)
        return results

    async def answer(self, query: str, limit: int = 5, use_llm: bool = False) -> dict[str, Any]:
        citations = self.search(query, limit)
        if not citations:
            return {
                "query": query,
                "answer": "Je n'ai trouvé aucun passage pertinent dans les documents indexés.",
                "citations": [],
                "provider": "local",
                "fallback_used": False,
            }

        local_answer = " ".join(
            f"Selon « {item['title']} » [{index + 1}], {item['excerpt']}" for index, item in enumerate(citations[:3])
        )
        if not use_llm:
            return {
                "query": query,
                "answer": local_answer,
                "citations": citations,
                "provider": "local",
                "fallback_used": False,
            }

        sources = "\n\n".join(
            f"[{index + 1}] {item['title']} ({item['source']}): {item['excerpt']}"
            for index, item in enumerate(citations)
        )
        result = await self.llm.generate(
            system_prompt=(
                "Réponds en français uniquement à partir des sources fournies. "
                "Cite les sources avec [1], [2], etc. Si elles sont insuffisantes, dis-le."
            ),
            user_prompt=f"Question: {query}\n\nSources:\n{sources}",
            local_fallback_text=local_answer,
            force_llm=True,
        )
        return {
            "query": query,
            "answer": result.text,
            "citations": citations,
            "provider": result.provider,
            "model": result.model,
            "fallback_used": result.fallback_used,
            "fallback_reason": result.fallback_reason,
        }
