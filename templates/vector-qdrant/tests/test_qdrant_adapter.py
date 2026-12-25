"""Tests de contrat de l'adaptateur Qdrant (transport factice, aucun réseau).

Vérifie que l'adaptateur parle à l'API REST de Qdrant avec les bons
chemins et les bons corps, et qu'il respecte le contrat du port
`VectorStore` du cœur : tri par score et filtrage par organisation.

Exécution : python3 -m unittest discover -s templates/vector-qdrant/tests
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from qdrant_vector_store import QdrantVectorStore  # noqa: E402


class FakeTransport:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, dict | None]] = []

    def __call__(self, method: str, path: str, payload: dict | None) -> dict:
        self.calls.append((method, path, payload))
        if path.endswith("/points/search"):
            return {
                "result": [
                    {"score": 0.91, "payload": {"chunk_id": "doc-1#0", "organization_id": "org-1"}},
                    {"score": 0.42, "payload": {"chunk_id": "doc-2#3", "organization_id": None}},
                ]
            }
        return {"result": True}


class QdrantAdapterContractTest(unittest.TestCase):
    def setUp(self) -> None:
        self.transport = FakeTransport()
        self.store = QdrantVectorStore(url="http://qdrant:6333", collection="chunks", request=self.transport)

    def test_declares_core_port(self) -> None:
        self.assertEqual(self.store.name, "qdrant")
        for method in ("upsert", "remove", "search"):
            self.assertTrue(callable(getattr(self.store, method)))

    def test_upsert_writes_point_with_payload(self) -> None:
        self.store.upsert("doc-1#0", [0.1, 0.2], organization_id="org-1")
        method, path, payload = self.transport.calls[-1]
        self.assertEqual(method, "PUT")
        self.assertTrue(path.endswith("/collections/chunks/points"))
        point = payload["points"][0]
        self.assertEqual(point["vector"], [0.1, 0.2])
        self.assertEqual(point["payload"], {"chunk_id": "doc-1#0", "organization_id": "org-1"})

    def test_search_maps_results_and_filters_by_org(self) -> None:
        results = self.store.search([0.5, 0.5], limit=2, organization_id="org-1")
        self.assertEqual(results, [("doc-1#0", 0.91), ("doc-2#3", 0.42)])
        _, _, payload = self.transport.calls[-1]
        conditions = payload["filter"]["should"]
        self.assertIn({"key": "organization_id", "match": {"value": "org-1"}}, conditions)
        self.assertIn({"is_null": {"key": "organization_id"}}, conditions)

    def test_search_without_org_sends_no_filter(self) -> None:
        self.store.search([0.1], limit=5)
        _, _, payload = self.transport.calls[-1]
        self.assertNotIn("filter", payload)

    def test_remove_deletes_the_point(self) -> None:
        self.store.remove("doc-1#0")
        method, path, payload = self.transport.calls[-1]
        self.assertEqual(method, "POST")
        self.assertTrue(path.endswith("/points/delete"))
        self.assertEqual(len(payload["points"]), 1)


if __name__ == "__main__":
    unittest.main()
