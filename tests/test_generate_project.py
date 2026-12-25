"""Tests du générateur de projet (v0.7.0), bibliothèque standard uniquement.

Chaque combinaison de briques est générée dans un dossier temporaire :
on vérifie les fichiers produits, le manifeste, l'absence des briques
non demandées, l'absence de secrets et le refus des cibles invalides.

Exécution : python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

import json
import py_compile
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "generate-project.py"


def run_generator(target: Path, *extra: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--target", str(target), *extra],
        capture_output=True,
        text=True,
        timeout=120,
    )


class GenerateProjectTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)

    def test_list_mode(self) -> None:
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--list"], capture_output=True, text=True, timeout=60
        )
        self.assertEqual(result.returncode, 0)
        self.assertIn("backend", result.stdout)
        self.assertIn("vector-qdrant", result.stdout)

    def test_backend_only(self) -> None:
        target = self.base / "p-backend"
        result = run_generator(target, "--name", "projet-backend")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((target / "backend" / "app" / "main.py").is_file())
        self.assertTrue((target / "docker-compose.yml").is_file())
        self.assertTrue((target / ".env.example").is_file())
        self.assertFalse((target / "frontend").exists())
        self.assertFalse((target / "mcp-server").exists())
        self.assertFalse((target / "templates").exists())
        manifest = json.loads((target / ".agentique-generated.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["components"], ["backend"])
        self.assertEqual(manifest["name"], "projet-backend")
        self.assertIn("projet-backend", (target / "README.md").read_text(encoding="utf-8"))

    def test_backend_and_frontend(self) -> None:
        target = self.base / "p-full"
        result = run_generator(target, "--components", "backend,frontend")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((target / "frontend" / "package.json").is_file())
        self.assertFalse((target / "frontend" / "node_modules").exists())

    def test_mcp_only(self) -> None:
        target = self.base / "p-mcp"
        result = run_generator(target, "--components", "mcp")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((target / "mcp-server" / "server.py").is_file())
        self.assertFalse((target / "backend").exists())

    def test_worker_only_compiles(self) -> None:
        target = self.base / "p-worker"
        result = run_generator(target, "--components", "worker")
        self.assertEqual(result.returncode, 0, result.stderr)
        worker = target / "worker" / "worker.py"
        self.assertTrue(worker.is_file())
        py_compile.compile(str(worker), doraise=True)

    def test_docs_only(self) -> None:
        target = self.base / "p-docs"
        result = run_generator(target, "--components", "docs")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((target / "docs" / "architecture.md").is_file())
        self.assertFalse((target / "backend").exists())

    def test_templates_selection(self) -> None:
        target = self.base / "p-tpl"
        result = run_generator(target, "--templates", "vector-qdrant,mcp-airflow")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((target / "templates" / "vector-qdrant" / "docker-compose.yml").is_file())
        self.assertTrue((target / "templates" / "mcp-airflow" / "server.py").is_file())
        self.assertFalse((target / "templates" / "temporal-workflow").exists())
        manifest = json.loads((target / ".agentique-generated.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["templates"], ["vector-qdrant", "mcp-airflow"])

    def test_templates_all(self) -> None:
        target = self.base / "p-all"
        result = run_generator(target, "--components", "backend", "--templates", "all")
        self.assertEqual(result.returncode, 0, result.stderr)
        manifest = json.loads((target / ".agentique-generated.json").read_text(encoding="utf-8"))
        self.assertEqual(len(manifest["templates"]), 8)

    def test_unknown_component_is_refused(self) -> None:
        result = run_generator(self.base / "p-bad", "--components", "backend,inconnu")
        self.assertNotEqual(result.returncode, 0)

    def test_non_empty_target_requires_force(self) -> None:
        target = self.base / "p-busy"
        target.mkdir()
        (target / "deja-la.txt").write_text("contenu", encoding="utf-8")
        refused = run_generator(target, "--components", "docs")
        self.assertNotEqual(refused.returncode, 0)
        forced = run_generator(target, "--components", "docs", "--force")
        self.assertEqual(forced.returncode, 0, forced.stderr)

    def test_generated_tree_has_no_secret_nor_redacted(self) -> None:
        target = self.base / "p-clean"
        result = run_generator(target, "--components", "backend,mcp,worker,docs", "--templates", "all")
        self.assertEqual(result.returncode, 0, result.stderr)
        offenders = []
        for path in target.rglob("*"):
            if path.is_file():
                if path.name == ".env":
                    offenders.append(f"fichier .env copié : {path}")
                if "<redacted>" in path.read_text(encoding="utf-8", errors="ignore"):
                    offenders.append(f"marqueur <redacted> : {path}")
        self.assertEqual(offenders, [])


if __name__ == "__main__":
    unittest.main()
