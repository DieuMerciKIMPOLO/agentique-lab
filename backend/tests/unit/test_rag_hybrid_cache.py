from __future__ import annotations

import asyncio

from app.cache import MemoryCache
from app.config import Settings
from app.llm import LlmService
from app.rag import RagIndex
from app.services.rag_service import RagService
from app.tools import ToolDefinition, ToolRegistry


def make_service(cache_enabled: bool = True) -> tuple[RagService, RagIndex, MemoryCache]:
    index = RagIndex(seed=True)
    cache = MemoryCache()
    service = RagService(
        index,
        LlmService(Settings()),
        cache=cache,
        cache_enabled=cache_enabled,
        cache_ttl_seconds=60,
    )
    return service, index, cache


def test_rag_search_filters_chunks_by_organization() -> None:
    index = RagIndex(seed=False)
    index.add_document(
        "Guide déploiement",
        "Le déploiement Kubernetes de la plateforme data utilise des manifests versionnés.",
        "wiki interne",
        organization_id="org-a",
    )
    index.add_document(
        "Guide déploiement concurrent",
        "Le déploiement Kubernetes concurrent repose sur des scripts manuels.",
        "wiki externe",
        organization_id="org-b",
    )
    results_a = index.search("déploiement Kubernetes", organization_id="org-a")
    titles_a = {result["title"] for result in results_a}
    assert "Guide déploiement" in titles_a
    assert "Guide déploiement concurrent" not in titles_a
    # Sans filtre explicite, tout l'index reste interrogeable (compatibilité).
    assert len(index.search("déploiement Kubernetes")) >= 2
    # Les fragments portent les deux scores de la recherche hybride.
    assert all("lexical_score" in result and "vector_score" in result for result in results_a)


def test_seeded_documents_visible_to_any_organization() -> None:
    index = RagIndex(seed=True)
    results = index.search("harness d'agent tâches longues", organization_id="org-quelconque")
    assert results
    assert results[0]["title"] == "Architecture d'un harness d'agent"


def test_rag_cache_hit_and_invalidation_on_new_document() -> None:
    service, index, _cache = make_service()
    calls = {"count": 0}
    original_search = index.search

    def counting_search(*args, **kwargs):
        calls["count"] += 1
        return original_search(*args, **kwargs)

    index.search = counting_search  # type: ignore[method-assign]
    first = service.search("harness d'agent", organization_id="org-a")
    second = service.search("harness d'agent", organization_id="org-a")
    assert first == second
    assert calls["count"] == 1  # deuxième appel servi par le cache
    # Une autre organisation a sa propre entrée de cache.
    service.search("harness d'agent", organization_id="org-b")
    assert calls["count"] == 2
    # Ajout de document : la version d'index change, le cache est invalidé.
    index.add_document("Nouveau", "Un harness d'agent orchestre les tâches.", "test", organization_id="org-a")
    service.search("harness d'agent", organization_id="org-a")
    assert calls["count"] == 3


def test_rag_cache_disabled_bypasses_cache() -> None:
    service, index, _cache = make_service(cache_enabled=False)
    calls = {"count": 0}
    original_search = index.search

    def counting_search(*args, **kwargs):
        calls["count"] += 1
        return original_search(*args, **kwargs)

    index.search = counting_search  # type: ignore[method-assign]
    service.search("harness d'agent")
    service.search("harness d'agent")
    assert calls["count"] == 2


def test_tool_registry_caches_read_tools_only() -> None:
    async def scenario() -> None:
        cache = MemoryCache()
        registry = ToolRegistry(cache=cache, cache_enabled=True, cache_ttl_seconds=60)
        calls = {"read": 0, "write": 0}

        def read_handler(args):
            calls["read"] += 1
            return {"value": args["value"]}

        def write_handler(args):
            calls["write"] += 1
            return {"ok": True}

        registry.register(
            ToolDefinition(
                name="demo.read",
                description="lecture",
                permission="read",
                requires_approval=False,
                input_schema={"type": "object", "properties": {}},
                handler=read_handler,
            )
        )
        registry.register(
            ToolDefinition(
                name="demo.write",
                description="écriture",
                permission="write",
                requires_approval=False,
                input_schema={"type": "object", "properties": {}},
                handler=write_handler,
            )
        )
        assert await registry.invoke("demo.read", {"value": 3}) == {"value": 3}
        assert await registry.invoke("demo.read", {"value": 3}) == {"value": 3}
        assert calls["read"] == 1  # deuxième appel servi par le cache
        assert await registry.invoke("demo.read", {"value": 4}) == {"value": 4}
        assert calls["read"] == 2
        await registry.invoke("demo.write", {})
        await registry.invoke("demo.write", {})
        assert calls["write"] == 2  # jamais mis en cache
        assert registry.invalidate_cache() >= 1
        assert await registry.invoke("demo.read", {"value": 3}) == {"value": 3}
        assert calls["read"] == 3

    asyncio.run(scenario())


def test_memory_cache_delete_prefix() -> None:
    cache = MemoryCache()
    cache.set("rag:search:a", [1])
    cache.set("rag:search:b", [2])
    cache.set("tool:x", [3])
    assert cache.delete_prefix("rag:") == 2
    assert cache.get("rag:search:a") is None
    assert cache.get("tool:x") == [3]
    cache.delete("tool:x")
    assert cache.get("tool:x") is None
