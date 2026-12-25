"""Tests de la classification par bloc (repli local, bibliothèque standard).

L'appel Mistral n'est pas testé ici (aucune clé en CI) : on vérifie le
découpage en blocs, la détection de niveau, les types d'erreur du repli
local et le comportement de repli explicite sans clé.

Exécution : python3 -m unittest discover -s use-cases/spark-logs/tests -v
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

CASE_DIR = Path(__file__).resolve().parents[1]
FIXTURES = CASE_DIR / "fixtures"
sys.path.insert(0, str(CASE_DIR))

from classify import classify_document, classify_local, split_blocks  # noqa: E402


def _fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


class SplitBlocksTest(unittest.TestCase):
    def test_stack_lines_stay_attached_to_their_block(self) -> None:
        blocks = split_blocks(_fixture("executor-oom.log"))
        oom_blocks = [block for block in blocks if "OutOfMemoryError" in block and "TaskSetManager" in block]
        self.assertTrue(oom_blocks, "la ligne WARN et sa pile doivent former un seul bloc")
        self.assertIn("UnsafeRow", oom_blocks[0])

    def test_empty_text_gives_no_block(self) -> None:
        self.assertEqual(split_blocks("  \n\n"), [])


class ClassifyLocalTest(unittest.TestCase):
    def test_oom_log_has_error_block_typed_spark_executor_oom(self) -> None:
        result = classify_local(_fixture("executor-oom.log"))
        errors = [block for block in result.blocks if block.level == "error"]
        self.assertTrue(errors)
        self.assertIn("spark_executor_oom", {block.error_type for block in result.blocks})
        self.assertTrue(all(block.proposed_fix for block in result.blocks if block.error_type))

    def test_nominal_log_has_no_error_nor_warning(self) -> None:
        result = classify_local(_fixture("nominal.log"))
        counts = result.counts()
        self.assertEqual(counts["error"], 0)
        self.assertEqual(counts["warning"], 0)
        self.assertGreater(counts["info"], 0)

    def test_spill_log_has_warning_blocks(self) -> None:
        result = classify_local(_fixture("shuffle-spill.log"))
        counts = result.counts()
        self.assertEqual(counts["error"], 0)
        self.assertGreaterEqual(counts["warning"], 1)
        self.assertIn("shuffle_spill", {block.error_type for block in result.blocks})


class ClassifyDocumentFallbackTest(unittest.TestCase):
    def test_without_api_key_falls_back_explicitly(self) -> None:
        result = classify_document(_fixture("executor-oom.log"), env={})
        self.assertEqual(result.engine, "local-rules")
        self.assertTrue(result.fallback_used)
        self.assertIn("MISTRAL_API_KEY", result.fallback_reason or "")


if __name__ == "__main__":
    unittest.main()
