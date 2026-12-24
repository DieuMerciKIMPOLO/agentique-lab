from __future__ import annotations

from typing import Any

from ..llm import LlmService
from ..observability import Observability
from ..rag import RagIndex


class RagService:
    """Recherche documentaire et synthèse strictement sourcée."""

    def __init__(self, index: RagIndex, llm: LlmService, observability: Observability | None = None) -> None:
        self.index = index
        self.llm = llm
        self.observability = observability

    def search(self, query: str, limit: int = 5) -> list[dict[str, Any]]:
        if self.observability:
            with self.observability.tracer.span("rag.search", **{"rag.limit": limit}):
                return self.index.search(query, limit)
        return self.index.search(query, limit)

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
