"""Tests des adaptateurs `LogSource` sur fixtures (bibliothèque standard).

Aucun Spark, aucun service externe : les adaptateurs dossier travaillent
sur `fixtures/`, l'adaptateur HTTP sur un serveur local éphémère.

Exécution : python3 -m unittest discover -s use-cases/spark-logs/tests -v
"""

from __future__ import annotations

import json
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

CASE_DIR = Path(__file__).resolve().parents[1]
FIXTURES = CASE_DIR / "fixtures"
sys.path.insert(0, str(CASE_DIR))

from log_source import (  # noqa: E402
    DirectoryLogSource,
    HttpLogSource,
    SparkLogSource,
    StubLogSource,
    build_log_source,
)


class DirectoryLogSourceTest(unittest.TestCase):
    def test_reads_all_log_files_sorted(self) -> None:
        documents = DirectoryLogSource(FIXTURES).list_documents()
        self.assertEqual([doc.source_id for doc in documents], ["executor-oom", "nominal", "shuffle-spill"])
        self.assertTrue(all(doc.text.strip() for doc in documents))
        self.assertTrue(all(doc.labels == {} for doc in documents))

    def test_missing_directory_returns_empty(self) -> None:
        self.assertEqual(DirectoryLogSource(FIXTURES / "absent").list_documents(), [])


class SparkLogSourceTest(unittest.TestCase):
    def test_labels_are_attached_and_title_uses_description(self) -> None:
        documents = {doc.source_id: doc for doc in SparkLogSource(FIXTURES).list_documents()}
        oom = documents["executor-oom"]
        self.assertEqual(oom.labels["expected_category"], "spark_executor_oom")
        self.assertEqual(oom.labels["expected_level"], "error")
        self.assertIn("dépassement mémoire", oom.title.lower())
        self.assertEqual(documents["nominal"].labels["expected_level"], "none")

    def test_source_name_is_spark(self) -> None:
        self.assertEqual(SparkLogSource(FIXTURES).name, "spark")


class _Handler(BaseHTTPRequestHandler):
    payload = b""

    def do_GET(self) -> None:  # noqa: N802 - API http.server
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(type(self).payload)

    def log_message(self, *args) -> None:
        pass


class HttpLogSourceTest(unittest.TestCase):
    def _serve(self, payload: bytes) -> str:
        _Handler.payload = payload
        server = HTTPServer(("127.0.0.1", 0), _Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_port}/logs"

    def test_json_list_payload(self) -> None:
        url = self._serve(json.dumps([{"id": "svc-1", "title": "Service A", "text": "ERROR boom"}]).encode())
        documents = HttpLogSource(url).list_documents()
        self.assertEqual(len(documents), 1)
        self.assertEqual(documents[0].source_id, "svc-1")
        self.assertIn("ERROR boom", documents[0].text)

    def test_plain_text_payload_becomes_single_document(self) -> None:
        url = self._serve(b"INFO demarrage\nWARN lenteur passee")
        documents = HttpLogSource(url).list_documents()
        self.assertEqual(len(documents), 1)
        self.assertIn("WARN lenteur", documents[0].text)


class FactoryTest(unittest.TestCase):
    def test_builds_each_adapter_from_env(self) -> None:
        self.assertIsInstance(build_log_source({"LOG_SOURCE_TYPE": "spark", "LOG_SOURCE_PATH": str(FIXTURES)}), SparkLogSource)
        self.assertIsInstance(build_log_source({"LOG_SOURCE_TYPE": "file", "LOG_SOURCE_PATH": str(FIXTURES)}), DirectoryLogSource)
        self.assertIsInstance(build_log_source({"LOG_SOURCE_TYPE": "stub"}), StubLogSource)
        self.assertIsInstance(
            build_log_source({"LOG_SOURCE_TYPE": "http", "LOG_SOURCE_URL": "http://127.0.0.1:9/logs"}),
            HttpLogSource,
        )

    def test_http_requires_url(self) -> None:
        with self.assertRaises(ValueError):
            build_log_source({"LOG_SOURCE_TYPE": "http"})

    def test_unknown_type_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            build_log_source({"LOG_SOURCE_TYPE": "carrier-pigeon"})

    def test_stub_documents_are_labelled(self) -> None:
        documents = StubLogSource().list_documents()
        self.assertEqual(len(documents), 2)
        self.assertTrue(all(doc.labels for doc in documents))


if __name__ == "__main__":
    unittest.main()
