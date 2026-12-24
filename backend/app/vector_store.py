"""Vector store : port et adaptateur mémoire local.

Le port `VectorStore` conserve les vecteurs des fragments RAG et répond à
une recherche par similarité cosinus, avec filtrage optionnel par
organisation (isolation multi-tenant au niveau des fragments).

L'adaptateur par défaut est en mémoire (recherche exhaustive, adaptée à
l'échelle du prototype). Deux adaptateurs externes sont prévus par le
port et documentés dans `docs/modules/rag.md` :

- **pgvector** : table PostgreSQL `chunk_embeddings (chunk_id, organization_id,
  embedding vector(n))`, recherche par opérateur `<=>` ;
- **Qdrant** : collection dédiée, payload `organization_id` filtré côté
  serveur.

Ils partagent exactement ce contrat : `upsert`, `search`, `remove`.
"""

from __future__ import annotations

import math
from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class VectorStore(Protocol):
    name: str

    def upsert(self, chunk_id: str, vector: list[float], organization_id: str | None = None) -> None: ...

    def remove(self, chunk_id: str) -> None: ...

    def search(
        self, vector: list[float], limit: int = 5, organization_id: str | None = None
    ) -> list[tuple[str, float]]:
        """Retourne `(chunk_id, score cosinus)` triés par score décroissant.

        `organization_id=None` désactive le filtrage ; sinon seuls les
        fragments sans organisation (données de démonstration) ou de cette
        organisation sont candidats.
        """
        ...


def _cosine(left: list[float], right: list[float]) -> float:
    dot = sum(a * b for a, b in zip(left, right, strict=False))
    norm_left = math.sqrt(sum(a * a for a in left))
    norm_right = math.sqrt(sum(b * b for b in right))
    if norm_left == 0 or norm_right == 0:
        return 0.0
    return dot / (norm_left * norm_right)


class MemoryVectorStore:
    """Recherche exhaustive en mémoire : simple, exacte, testable."""

    name = "memory"

    def __init__(self) -> None:
        self._vectors: dict[str, tuple[list[float], str | None]] = {}

    def upsert(self, chunk_id: str, vector: list[float], organization_id: str | None = None) -> None:
        self._vectors[chunk_id] = (list(vector), organization_id)

    def remove(self, chunk_id: str) -> None:
        self._vectors.pop(chunk_id, None)

    def search(
        self, vector: list[float], limit: int = 5, organization_id: str | None = None
    ) -> list[tuple[str, float]]:
        scored: list[tuple[str, float]] = []
        for chunk_id, (candidate, chunk_org) in self._vectors.items():
            if organization_id is not None and chunk_org is not None and chunk_org != organization_id:
                continue
            score = _cosine(vector, candidate)
            if score > 0:
                scored.append((chunk_id, score))
        return sorted(scored, key=lambda item: item[1], reverse=True)[:limit]

    def __len__(self) -> int:
        return len(self._vectors)


def build_vector_store(kind: str) -> VectorStore:
    if kind != "memory":
        # pgvector/Qdrant : adaptateurs documentés, non livrés dans cette
        # release ; repli explicite sur la mémoire plutôt qu'un échec.
        kind = "memory"
    return MemoryVectorStore()


def chunk_metadata(chunk: dict[str, Any]) -> str | None:
    """Organisation d'un fragment, pour les adaptateurs qui la stockent."""
    return chunk.get("organization_id")
