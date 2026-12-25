"""Tests de contrat de l'adaptateur pgvector (fausse connexion DB-API).

Vérifie les requêtes émises (upsert idempotent, suppression, recherche
cosinus avec filtrage par organisation) sans serveur PostgreSQL.

Exécution : python3 -m unittest discover -s templates/vector-pgvector/tests
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pgvector_vector_store import PgVectorVectorStore  # noqa: E402


class FakeCursor:
    def __init__(self, conn: "FakeConnection") -> None:
        self._conn = conn

    def __enter__(self) -> "FakeCursor":
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def execute(self, sql: str, params: tuple | None = None) -> None:
        self._conn.queries.append((" ".join(sql.split()), params))

    def fetchall(self) -> list[tuple[str, float]]:
        return [("doc-1#0", 0.87), ("doc-2#1", 0.35)]


class FakeConnection:
    def __init__(self) -> None:
        self.queries: list[tuple[str, tuple | None]] = []
        self.committed = False

    def __enter__(self) -> "FakeConnection":
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def cursor(self) -> FakeCursor:
        return FakeCursor(self)

    def commit(self) -> None:
        self.committed = True


class PgVectorAdapterContractTest(unittest.TestCase):
    def setUp(self) -> None:
        self.conn = FakeConnection()
        self.store = PgVectorVectorStore(connect=lambda: self.conn)

    def test_declares_core_port(self) -> None:
        self.assertEqual(self.store.name, "pgvector")
        for method in ("upsert", "remove", "search"):
            self.assertTrue(callable(getattr(self.store, method)))

    def test_upsert_is_idempotent_insert(self) -> None:
        self.store.upsert("doc-1#0", [0.1, 0.2], organization_id="org-1")
        sql, params = self.conn.queries[-1]
        self.assertIn("INSERT INTO chunk_embeddings", sql)
        self.assertIn("ON CONFLICT (chunk_id) DO UPDATE", sql)
        self.assertEqual(params[0], "doc-1#0")
        self.assertEqual(params[1], "org-1")
        self.assertEqual(params[2], "[0.1,0.2]")
        self.assertTrue(self.conn.committed)

    def test_search_without_org_has_no_tenant_filter(self) -> None:
        results = self.store.search([0.5, 0.5], limit=2)
        self.assertEqual(results, [("doc-1#0", 0.87), ("doc-2#1", 0.35)])
        sql, _ = self.conn.queries[-1]
        self.assertNotIn("organization_id IS NULL", sql)
        self.assertIn("<=>", sql)

    def test_search_with_org_filters_tenant(self) -> None:
        self.store.search([0.5], limit=5, organization_id="org-1")
        sql, params = self.conn.queries[-1]
        self.assertIn("organization_id IS NULL OR organization_id = %s", sql)
        self.assertIn("org-1", params)

    def test_remove_deletes_by_chunk_id(self) -> None:
        self.store.remove("doc-1#0")
        sql, params = self.conn.queries[-1]
        self.assertIn("DELETE FROM chunk_embeddings WHERE chunk_id = %s", sql)
        self.assertEqual(params, ("doc-1#0",))


if __name__ == "__main__":
    unittest.main()
