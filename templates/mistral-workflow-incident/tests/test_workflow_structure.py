"""Test de structure du template `mistral-workflow-incident` (stdlib).

Le workflow s'exécute côté Mistral ; ce test vérifie le contrat du
squelette : compilation des sources, nom de workflow distinct de
l'exemple d'origine, signal d'approbation humaine, et garantie qu'aucune
action externe n'est appliquée.

Exécution : python3 -m unittest discover -s templates/mistral-workflow-incident/tests
"""

from __future__ import annotations

import py_compile
import unittest
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parents[1]
SOURCE = (TEMPLATE / "workflows" / "incident.py").read_text(encoding="utf-8")


class MistralWorkflowStructureTest(unittest.TestCase):
    def test_sources_compile(self) -> None:
        for source in (
            TEMPLATE / "workflows" / "incident.py",
            TEMPLATE / "entrypoints" / "worker.py",
            TEMPLATE / "incident_workflow.py",
        ):
            py_compile.compile(str(source), doraise=True)

    def test_workflow_name_is_the_template_one(self) -> None:
        self.assertIn('name="incident-analysis-template"', SOURCE)
        self.assertNotIn('name="incident-analysis")', SOURCE)

    def test_human_approval_signal_exists(self) -> None:
        self.assertIn('signal(name="human_approval")', SOURCE)
        self.assertIn("ApprovalInput", SOURCE)

    def test_no_external_action_is_applied(self) -> None:
        self.assertIn("external_action_applied=False", SOURCE)

    def test_worker_registers_the_workflow(self) -> None:
        worker = (TEMPLATE / "entrypoints" / "worker.py").read_text(encoding="utf-8")
        self.assertIn("IncidentAnalysisTemplateWorkflow", worker)
        self.assertIn("run_worker", worker)


if __name__ == "__main__":
    unittest.main()
