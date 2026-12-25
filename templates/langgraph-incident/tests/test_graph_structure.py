"""Test de structure du template `langgraph-incident` (bibliothèque standard).

Le graphe exige LangGraph et un cœur en ligne pour s'exécuter ; ce test
vérifie donc le contrat structurel du squelette, sans rien importer
d'externe : nœuds attendus, arêtes, nœud d'approbation par interruption,
et appels aux deux routes du cœur.

Exécution : python3 -m unittest discover -s templates/langgraph-incident/tests
"""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parents[1]
SOURCE = (TEMPLATE / "graph.py").read_text(encoding="utf-8")
TREE = ast.parse(SOURCE)


def _function_names() -> set[str]:
    return {node.name for node in ast.walk(TREE) if isinstance(node, ast.FunctionDef)}


class LangGraphStructureTest(unittest.TestCase):
    def test_entrypoint_and_nodes_exist(self) -> None:
        names = _function_names()
        self.assertIn("build_graph", names)
        for node_name in ("analyze", "human_approval", "record_decision"):
            self.assertIn(node_name, names)
            self.assertIn(f'add_node("{node_name}"', SOURCE)

    def test_edges_form_the_expected_chain(self) -> None:
        for edge in (
            'add_edge(START, "analyze")',
            'add_edge("analyze", "human_approval")',
            'add_edge("human_approval", "record_decision")',
            'add_edge("record_decision", END)',
        ):
            self.assertIn(edge, SOURCE)

    def test_approval_is_a_human_interrupt(self) -> None:
        self.assertIn("interrupt(", SOURCE)

    def test_calls_the_core_api(self) -> None:
        self.assertIn("/api/incidents/analyze", SOURCE)
        self.assertIn("/approval", SOURCE)

    def test_config_example_is_documented(self) -> None:
        config = (TEMPLATE / "config.example.yaml").read_text(encoding="utf-8")
        self.assertIn("agentique_api_url", config)
        self.assertIn("approval_timeout_hours", config)


if __name__ == "__main__":
    unittest.main()
