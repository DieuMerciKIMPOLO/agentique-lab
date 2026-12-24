from __future__ import annotations

import math

from app.embeddings import HashingEmbedder, build_embedder
from app.vector_store import MemoryVectorStore, build_vector_store


def test_hashing_embedder_is_deterministic_and_normalized() -> None:
    embedder = HashingEmbedder(dimension=64)
    first = embedder.embed("Les tâches longues du harness")
    second = embedder.embed("Les tâches longues du harness")
    assert first == second
    assert len(first) == 64
    assert math.isclose(math.sqrt(sum(value * value for value in first)), 1.0)
    assert embedder.embed("") == [0.0] * 64
    assert build_embedder("local", 32).dimension == 32
    # Fournisseur inconnu : repli local explicite, jamais d'échec.
    assert build_embedder("inconnu", 32).dimension == 32


def test_hashing_embedder_ranks_similar_text_closer() -> None:
    embedder = HashingEmbedder(dimension=256)
    base = embedder.embed("incident pyspark mémoire executor")
    close = embedder.embed("mémoire executor pyspark incident")
    far = embedder.embed("recette de cuisine au chocolat")

    def cosine(left: list[float], right: list[float]) -> float:
        return sum(a * b for a, b in zip(left, right, strict=False))

    assert cosine(base, close) > cosine(base, far)


def test_memory_vector_store_filters_by_organization() -> None:
    store = build_vector_store("memory")
    assert isinstance(store, MemoryVectorStore)
    store.upsert("chunk-a", [1.0, 0.0], organization_id="org-a")
    store.upsert("chunk-b", [0.9, 0.1], organization_id="org-b")
    store.upsert("chunk-demo", [0.8, 0.2], organization_id=None)

    all_ids = {chunk_id for chunk_id, _ in store.search([1.0, 0.0], limit=10)}
    assert all_ids == {"chunk-a", "chunk-b", "chunk-demo"}

    org_a_ids = {chunk_id for chunk_id, _ in store.search([1.0, 0.0], limit=10, organization_id="org-a")}
    # Le fragment d'une autre organisation est exclu ; la démo reste visible.
    assert org_a_ids == {"chunk-a", "chunk-demo"}

    store.remove("chunk-a")
    assert {chunk_id for chunk_id, _ in store.search([1.0, 0.0], limit=10)} == {"chunk-b", "chunk-demo"}
