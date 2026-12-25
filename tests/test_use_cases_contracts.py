"""Contrats structurels des cas d'usage (v0.8.0, bibliothèque standard).

Un cas d'usage est un paquet **séparé du cœur**, construit par-dessus le
projet : dossier dédié sous `use-cases/`, README d'utilisation, fichier
de configuration exemple, tests propres, aucun marqueur `<redacted>`,
aucun secret évident. Le générateur de projet ne doit jamais intégrer
un cas d'usage : il reste générique (garde vérifiée ici).

Exécution : python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
USE_CASES_DIR = REPO_ROOT / "use-cases"
CASE_DIR = USE_CASES_DIR / "spark-logs"
SECRET_ASSIGNMENT = re.compile(r"(?i)(api_key|password|passwd|secret|token)\s*=\s*['\"][^'\"]{12,}['\"]")
TEXT_SUFFIXES = {".py", ".md", ".yml", ".yaml", ".json", ".txt", ".conf", ".properties", ".example", ".ipynb"}


def _iter_text_files(folder: Path):
    for path in sorted(folder.rglob("*")):
        if path.is_file() and (path.suffix in TEXT_SUFFIXES or path.name == ".env.example"):
            yield path


class SparkLogsStructureTest(unittest.TestCase):
    def test_use_case_folder_and_entry_points_exist(self) -> None:
        self.assertTrue((USE_CASES_DIR / "README.md").is_file(), "index des cas d'usage manquant")
        for relative in (
            "README.md",
            ".env.example",
            "log_source.py",
            "classify.py",
            "pipeline.py",
            "scenarios/jobs.py",
            "scenarios/run_scenario.py",
            "conf/spark-defaults.conf",
            "conf/log4j2-scenario.properties",
        ):
            self.assertTrue((CASE_DIR / relative).is_file(), f"fichier manquant : {relative}")

    def test_readme_is_substantial(self) -> None:
        readme = (CASE_DIR / "README.md").read_text(encoding="utf-8")
        self.assertGreater(len(readme), 1500, "README du cas d'usage trop pauvre")
        for keyword in ("Jupyter", "Spark UI", "History Server", "LOG_SOURCE_TYPE"):
            self.assertIn(keyword, readme, f"le README doit documenter : {keyword}")

    def test_notebooks_are_valid_nbformat(self) -> None:
        notebooks = sorted((CASE_DIR / "notebooks").glob("*.ipynb"))
        self.assertGreaterEqual(len(notebooks), 5, "au moins 5 notebooks de scénarios et d'analyse")
        for notebook in notebooks:
            with self.subTest(notebook=notebook.name):
                parsed = json.loads(notebook.read_text(encoding="utf-8"))
                self.assertEqual(parsed.get("nbformat"), 4)
                self.assertTrue(parsed.get("cells"))

    def test_tests_and_fixtures_present(self) -> None:
        tests = sorted((CASE_DIR / "tests").glob("test_*.py"))
        self.assertGreaterEqual(len(tests), 3, "tests de contrat des adaptateurs attendus")
        fixtures = sorted((CASE_DIR / "fixtures").glob("*.log"))
        self.assertGreaterEqual(len(fixtures), 3, "fixtures de logs attendues")
        labels = json.loads((CASE_DIR / "fixtures" / "labels.json").read_text(encoding="utf-8"))
        self.assertEqual({f.stem for f in fixtures}, set(labels), "chaque fixture doit être étiquetée")

    def test_no_redacted_marker_and_no_obvious_secret(self) -> None:
        offenders = []
        for path in _iter_text_files(CASE_DIR):
            content = path.read_text(encoding="utf-8", errors="ignore")
            if "<redacted>" in content:
                offenders.append(f"marqueur <redacted> : {path}")
            for match in SECRET_ASSIGNMENT.finditer(content):
                if "fictif" not in match.group(0).lower():
                    offenders.append(f"secret évident : {path} : {match.group(0)[:40]}")
        self.assertEqual(offenders, [])


class ComposeProfileTest(unittest.TestCase):
    def test_usecase_profile_services_exist_and_stay_optional(self) -> None:
        compose = (REPO_ROOT / "docker-compose.yml").read_text(encoding="utf-8")
        for service in ("jupyter-spark:", "spark-history:"):
            self.assertIn(service, compose)
        self.assertIn('profiles: ["usecase"]', compose)
        self.assertNotIn("<redacted>", compose)


class GeneratorBoundaryTest(unittest.TestCase):
    def test_generator_stays_generic_no_use_case_inside(self) -> None:
        generator = (REPO_ROOT / "scripts" / "generate-project.py").read_text(encoding="utf-8")
        self.assertNotIn("spark-logs", generator)
        self.assertNotIn("use-cases", generator)
        self.assertNotIn("use_cases", generator)


if __name__ == "__main__":
    unittest.main()
