"""Test de structure du template `temporal-workflow` (bibliothèque standard).

Le workflow exige un serveur Temporal pour s'exécuter ; ce test vérifie
le contrat structurel du squelette : compilation, workflow et signal
déclarés, activités branchées sur l'API du cœur, worker enregistré sur
la file attendue.

Exécution : python3 -m unittest discover -s templates/temporal-workflow/tests
"""

from __future__ import annotations

import py_compile
import unittest
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parents[1]
WORKFLOW = (TEMPLATE / "workflow.py").read_text(encoding="utf-8")
ACTIVITIES = (TEMPLATE / "activities.py").read_text(encoding="utf-8")
WORKER = (TEMPLATE / "worker.py").read_text(encoding="utf-8")


class TemporalStructureTest(unittest.TestCase):
    def test_sources_compile(self) -> None:
        for source in ("workflow.py", "activities.py", "worker.py"):
            py_compile.compile(str(TEMPLATE / source), doraise=True)

    def test_workflow_and_signal_are_declared(self) -> None:
        self.assertIn("@workflow.defn", WORKFLOW)
        self.assertIn("class IncidentAnalysisWorkflow", WORKFLOW)
        self.assertIn("human_approval", WORKFLOW)
        self.assertIn("wait_condition", WORKFLOW)

    def test_activities_call_the_core_api(self) -> None:
        self.assertIn("/api/incidents/analyze", ACTIVITIES)
        self.assertIn("/approval", ACTIVITIES)
        self.assertIn("@activity.defn", ACTIVITIES)

    def test_no_external_action_is_applied(self) -> None:
        self.assertIn('"external_action_applied": False', WORKFLOW)

    def test_worker_registers_workflow_and_activities(self) -> None:
        self.assertIn("IncidentAnalysisWorkflow", WORKER)
        self.assertIn("analyze_incident", WORKER)
        self.assertIn("record_decision", WORKER)
        self.assertIn("agentique-incident-analysis", WORKFLOW)


if __name__ == "__main__":
    unittest.main()
