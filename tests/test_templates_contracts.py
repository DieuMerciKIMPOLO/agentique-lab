"""Contrats structurels des templates de la v0.7.0 (bibliothèque standard).

Pour chaque template : dossier présent, README d'utilisation, fichier de
configuration exemple, au moins un test, et aucun marqueur `<redacted>`
ni secret évident dans tout le dossier `templates/`.

Exécution : python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
TEMPLATES_DIR = REPO_ROOT / "templates"

EXPECTED_TEMPLATES = {
    "vector-qdrant",
    "vector-pgvector",
    "mcp-airflow",
    "mcp-github",
    "langgraph-incident",
    "langchain-rag",
    "mistral-workflow-incident",
    "temporal-workflow",
}

CONFIG_PATTERNS = (".env.example", "config.example.yaml", "config.example.json", "pyproject.toml")
SECRET_ASSIGNMENT = re.compile(r"(?i)(api_key|password|passwd|secret|token)\s*=\s*['\"][^'\"]{12,}['\"]")


class TemplatesContractsTest(unittest.TestCase):
    def test_all_expected_templates_exist(self) -> None:
        present = {entry.name for entry in TEMPLATES_DIR.iterdir() if entry.is_dir()}
        self.assertEqual(present, EXPECTED_TEMPLATES)

    def test_each_template_is_documented_and_configured(self) -> None:
        for name in sorted(EXPECTED_TEMPLATES):
            folder = TEMPLATES_DIR / name
            with self.subTest(template=name):
                readme = folder / "README.md"
                self.assertTrue(readme.is_file(), "README.md manquant")
                self.assertGreater(len(readme.read_text(encoding="utf-8")), 400, "README trop pauvre")
                self.assertTrue(
                    any((folder / pattern).is_file() for pattern in CONFIG_PATTERNS),
                    "aucun fichier de configuration exemple",
                )

    def test_each_template_has_at_least_one_test(self) -> None:
        for name in sorted(EXPECTED_TEMPLATES):
            folder = TEMPLATES_DIR / name / "tests"
            with self.subTest(template=name):
                self.assertTrue(folder.is_dir(), "dossier tests/ manquant")
                self.assertTrue(list(folder.glob("test_*.py")), "aucun test_*.py")

    def test_no_redacted_marker_anywhere_in_templates(self) -> None:
        offenders = []
        for path in TEMPLATES_DIR.rglob("*"):
            if path.is_file() and path.suffix not in {".pyc"}:
                if "<redacted>" in path.read_text(encoding="utf-8", errors="ignore"):
                    offenders.append(str(path.relative_to(REPO_ROOT)))
        self.assertEqual(offenders, [])

    def test_no_obvious_secret_assignment_in_templates(self) -> None:
        offenders = []
        for path in TEMPLATES_DIR.rglob("*"):
            if path.is_file() and path.suffix in {".py", ".yml", ".yaml", ".toml", ".example"}:
                text = path.read_text(encoding="utf-8", errors="ignore")
                for match in SECRET_ASSIGNMENT.finditer(text):
                    value = match.group(0)
                    if "fictif" not in value and "exemple" not in value.lower():
                        offenders.append(f"{path.relative_to(REPO_ROOT)}: {match.group(1)}")
        self.assertEqual(offenders, [])


if __name__ == "__main__":
    unittest.main()
