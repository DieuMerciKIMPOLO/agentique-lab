"""Tests du pipeline d'analyse (bibliothèque standard, aucun réseau).

La soumission au cœur est remplacée par un faux connecteur injecté : on
vérifie la structure du rapport, la comparaison aux étiquettes et le
fait que le pipeline ne décide jamais à la place de l'humain (l'incident
reste en attente d'approbation).

Exécution : python3 -m unittest discover -s use-cases/spark-logs/tests -v
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

CASE_DIR = Path(__file__).resolve().parents[1]
FIXTURES = CASE_DIR / "fixtures"
sys.path.insert(0, str(CASE_DIR))

from log_source import SparkLogSource, StubLogSource  # noqa: E402
from pipeline import run_pipeline  # noqa: E402

_CATEGORY_BY_ID = {
    "executor-oom": "spark_executor_oom",
    "nominal": "unknown",
    "shuffle-spill": "unknown",
    "stub-oom": "spark_executor_oom",
    "stub-nominal": "unknown",
}


def _fake_submitter(title: str, logs: str) -> dict:
    for marker, category in _CATEGORY_BY_ID.items():
        if marker in logs or marker.replace("-", " ") in title.lower():
            return {
                "id": f"incident-{marker}",
                "category": category,
                "diagnosis": "Diagnostic simulé",
                "confidence": 0.9,
                "status": "awaiting_approval",
                "requires_human_approval": True,
            }
    return {
        "id": "incident-x",
        "category": "unknown",
        "diagnosis": "Diagnostic simulé",
        "confidence": 0.35,
        "status": "awaiting_approval",
        "requires_human_approval": True,
    }


class PipelineReportTest(unittest.TestCase):
    def test_report_structure_and_label_matching_on_fixtures(self) -> None:
        report = run_pipeline(SparkLogSource(FIXTURES), submitter=_fake_submitter, env={})
        self.assertEqual(report["source"], "spark")
        self.assertEqual(report["summary"]["total"], 3)
        by_id = {entry["source_id"]: entry for entry in report["documents"]}
        self.assertIs(by_id["executor-oom"]["verdict"]["match"], True)
        self.assertIs(by_id["nominal"]["verdict"]["match"], True)
        self.assertEqual(by_id["executor-oom"]["classification"]["engine"], "local-rules")
        self.assertEqual(by_id["executor-oom"]["incident"]["category"], "spark_executor_oom")

    def test_incidents_stay_awaiting_human_approval(self) -> None:
        report = run_pipeline(StubLogSource(), submitter=_fake_submitter, env={})
        for entry in report["documents"]:
            self.assertEqual(entry["incident"]["status"], "awaiting_approval")
            self.assertIs(entry["incident"]["requires_human_approval"], True)

    def test_without_submitter_no_incident_is_created(self) -> None:
        report = run_pipeline(StubLogSource(), env={})
        self.assertTrue(all(entry["incident"] is None for entry in report["documents"]))
        self.assertEqual(report["summary"]["total"], 2)


if __name__ == "__main__":
    unittest.main()
