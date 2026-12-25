"""Adaptateur PostgreSQL + pgvector pour le port `VectorStore` du cœur.

Le cœur (voir `backend/app/vector_store.py`) définit le port :

    upsert(chunk_id, vector, organization_id=None)
    remove(chunk_id)
    search(vector, limit=5, organization_id=None) -> [(chunk_id, score)]

Cet adaptateur l'implémente sur la table `chunk_embeddings` créée par
`db/init/01-pgvector.sql`. La recherche utilise l'opérateur de distance
cosinus de pgvector (`<=>`) et convertit la distance en score
(`score = 1 - distance`), comme le prévoit la documentation du port.

La fabrique de connexions est injectable : par défaut elle ouvre une
connexion `psycopg` (dépendance du cœur) à partir de `PGVECTOR_DSN` ;
les tests la remplacent par une fausse connexion DB-API.
"""

from __future__ import annotations

import os
from typing import Any, Callable


def _vector_literal(vector: list[float]) -> str:
    return "[" + ",".join(repr(float(component)) for component in vector) + "]"


def _default_connect() -> Any:
    import psycopg  # dépendance du cœur, importée paresseusement

    dsn = os.getenv("PGVECTOR_DSN", "postgresql://agentique:mot-de-passe-fictif@localhost:5433/agentique")
    return psycopg.connect(dsn)


class PgVectorVectorStore:
    """VectorStore durable adossé à PostgreSQL + pgvector."""

    name = "pgvector"

    def __init__(self, connect: Callable[[], Any] | None = None) -> None:
        self._connect = connect or _default_connect

    def upsert(self, chunk_id: str, vector: list[float], organization_id: str | None = None) -> None:
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO chunk_embeddings (chunk_id, organization_id, embedding)
                VALUES (%s, %s, %s::vector)
                ON CONFLICT (chunk_id) DO UPDATE
                    SET organization_id = EXCLUDED.organization_id,
                        embedding = EXCLUDED.embedding,
                        updated_at = now()
                """,
                (chunk_id, organization_id, _vector_literal(vector)),
            )
            conn.commit()

    def remove(self, chunk_id: str) -> None:
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute("DELETE FROM chunk_embeddings WHERE chunk_id = %s", (chunk_id,))
            conn.commit()

    def search(
        self, vector: list[float], limit: int = 5, organization_id: str | None = None
    ) -> list[tuple[str, float]]:
        literal = _vector_literal(vector)
        with self._connect() as conn, conn.cursor() as cur:
            if organization_id is None:
                cur.execute(
                    """
                    SELECT chunk_id, 1 - (embedding <=> %s::vector) AS score
                    FROM chunk_embeddings
                    ORDER BY embedding <=> %s::vector
                    LIMIT %s
                    """,
                    (literal, literal, limit),
                )
            else:
                cur.execute(
                    """
                    SELECT chunk_id, 1 - (embedding <=> %s::vector) AS score
                    FROM chunk_embeddings
                    WHERE organization_id IS NULL OR organization_id = %s
                    ORDER BY embedding <=> %s::vector
                    LIMIT %s
                    """,
                    (literal, organization_id, literal, limit),
                )
            return [(str(chunk_id), float(score)) for chunk_id, score in cur.fetchall()]
