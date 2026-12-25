"""Test de structure du template `langchain-rag` (bibliothèque standard).

La chaîne exige LangChain et un cœur en ligne pour s'exécuter ; ce test
vérifie le contrat structurel du squelette : point d'entrée, appel à la
route RAG du cœur, formatage des citations, configuration documentée.

Exécution : python3 -m unittest discover -s templates/langchain-rag/tests
"""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parents[1]
SOURCE = (TEMPLATE / "chain.py").read_text(encoding="utf-8")
TREE = ast.parse(SOURCE)


class LangChainRagStructureTest(unittest.TestCase):
    def test_entrypoints_exist(self) -> None:
        names = {node.name for node in ast.walk(TREE) if isinstance(node, ast.FunctionDef)}
        for expected in ("build_chain", "ask_core", "format_answer"):
            self.assertIn(expected, names)

    def test_chain_calls_the_core_rag_port(self) -> None:
        self.assertIn("/api/rag/answer", SOURCE)
        self.assertIn("RunnableLambda", SOURCE)

    def test_config_example_is_documented(self) -> None:
        config = (TEMPLATE / "config.example.yaml").read_text(encoding="utf-8")
        self.assertIn("agentique_api_url", config)
        self.assertIn("rag_limit", config)


if __name__ == "__main__":
    unittest.main()
