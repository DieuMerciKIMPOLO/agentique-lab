#!/usr/bin/env python3
"""Générateur de projet agentique-lab — instancie un squelette à briques.

Bibliothèque standard Python uniquement. Le générateur copie les
briques choisies du cœur (dépôt courant) vers un dossier cible et y
ajoute un README de démarrage et un manifeste JSON. Il est
**générique** : il ne connaît aucun cas d'usage métier ; les briques
sont le backend, le frontend, le serveur MCP, un worker autonome, la
documentation, et les templates optionnels du dossier `templates/`.

Exemples :

    # backend seul
    python3 scripts/generate-project.py --target ../mon-projet

    # backend + frontend + deux templates
    python3 scripts/generate-project.py --target ../mon-projet \\
        --components backend,frontend \\
        --templates vector-qdrant,mcp-airflow

    # serveur MCP seul
    python3 scripts/generate-project.py --target ../mon-mcp --components mcp

    # lister les briques disponibles
    python3 scripts/generate-project.py --list

Sécurité : le générateur refuse un dossier cible non vide sans
`--force`, refuse de générer dans le dépôt source, et ne copie aucun
fichier de secret (`.env` réel, clés) : seuls les `.env.example` du
dépôt, à valeurs fictives, sont repris.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
GENERATOR_VERSION = "0.7.0"

COMPONENTS = ("backend", "frontend", "mcp", "worker", "docs")

# Fichiers/dossiers jamais copiés : artefacts de build, caches, et tout
# fichier d'environnement réel (les `.env.example` restent copiés).
IGNORED_NAMES = {
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "node_modules",
    "dist",
    "htmlcov",
    ".coverage",
    ".git",
    ".venv",
    "venv",
}
IGNORED_SUFFIXES = {".pyc", ".pyo"}
SECRET_FILE_NAMES = {".env", ".env.local", "credentials.json"}


def available_templates() -> list[str]:
    templates_dir = REPO_ROOT / "templates"
    if not templates_dir.is_dir():
        return []
    return sorted(entry.name for entry in templates_dir.iterdir() if entry.is_dir())


def _ignore(_dir: str, names: list[str]) -> set[str]:
    ignored = set()
    for name in names:
        if name in IGNORED_NAMES or name in SECRET_FILE_NAMES or Path(name).suffix in IGNORED_SUFFIXES:
            ignored.add(name)
    return ignored


def _copy_tree(source: Path, destination: Path, written: list[str], target_root: Path) -> None:
    shutil.copytree(source, destination, ignore=_ignore, dirs_exist_ok=True)
    for path in sorted(destination.rglob("*")):
        if path.is_file():
            written.append(path.relative_to(target_root).as_posix())


WORKER_PY = '''"""Worker autonome généré par le générateur agentique-lab.

Squelette générique : ce worker interroge l'API REST du cœur
(`GET /api/tasks`), repère les tâches en attente et les traite via
`handle_task`, **à implémenter** selon le besoin du projet généré.
Il ne contient aucune logique métier.

Configuration par l'environnement : `AGENTIQUE_API_URL` (défaut
`http://localhost:8000`), `AGENTIQUE_API_TOKEN` (JWT si le cœur exige
l'authentification), `WORKER_POLL_SECONDS` (défaut 5).
"""

from __future__ import annotations

import json
import os
import time
import urllib.request
from typing import Any

API_URL = os.getenv("AGENTIQUE_API_URL", "http://localhost:8000").rstrip("/")
API_TOKEN = os.getenv("AGENTIQUE_API_TOKEN", "")
POLL_SECONDS = float(os.getenv("WORKER_POLL_SECONDS", "5"))


def _get(path: str) -> Any:
    req = urllib.request.Request(f"{API_URL}{path}")
    if API_TOKEN:
        req.add_header("Authorization", f"Bearer {API_TOKEN}")
    with urllib.request.urlopen(req, timeout=15) as response:  # noqa: S310 - URL opérateur
        return json.loads(response.read().decode("utf-8"))


def handle_task(task: dict[str, Any]) -> None:
    """Traite une tâche du cœur. À implémenter dans le projet généré."""
    raise NotImplementedError(f"handle_task à implémenter pour la tâche {task.get('id')}")


def main() -> None:
    print(f"Worker démarré — cœur : {API_URL} (scrutation {POLL_SECONDS}s)")
    while True:
        try:
            tasks = _get("/api/tasks")
        except Exception as exc:  # cœur injoignable : on réessaie
            print(f"Cœur injoignable : {exc}")
            time.sleep(POLL_SECONDS)
            continue
        for task in tasks if isinstance(tasks, list) else []:
            if task.get("status") in {"queued", "pending"}:
                handle_task(task)
        time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    main()
'''

WORKER_README = """# Worker autonome (généré)

Squelette de worker séparé du backend, produit par
`scripts/generate-project.py --components worker`.

- `worker.py` scrute `GET /api/tasks` du cœur et délègue chaque tâche
  en attente à `handle_task`, à implémenter selon le besoin du projet.
- Configuration par l'environnement : `AGENTIQUE_API_URL`,
  `AGENTIQUE_API_TOKEN`, `WORKER_POLL_SECONDS`.
- Aucune dépendance : bibliothèque standard Python uniquement.

Pour un worker adossé à la file distribuée du cœur (Redis) plutôt qu'à
la scrutation HTTP, réutiliser plutôt le patron des workers internes
du backend (`backend/app/orchestrator.py`).
"""


def _write_worker(target: Path, written: list[str]) -> None:
    worker_dir = target / "worker"
    worker_dir.mkdir(parents=True, exist_ok=True)
    (worker_dir / "worker.py").write_text(WORKER_PY, encoding="utf-8")
    (worker_dir / "README.md").write_text(WORKER_README, encoding="utf-8")
    written.extend(["worker/README.md", "worker/worker.py"])


def _readme(name: str, components: list[str], templates: list[str]) -> str:
    lines = [
        f"# {name}",
        "",
        "Projet généré par le générateur d'**agentique-lab** "
        f"(v{GENERATOR_VERSION}) : `scripts/generate-project.py`.",
        "",
        "## Briques incluses",
        "",
    ]
    lines += [f"- composant : `{component}`" for component in components]
    lines += [f"- template : `templates/{template}`" for template in templates]
    lines += [
        "",
        "## Démarrage rapide",
        "",
    ]
    if "backend" in components:
        lines.append("- Backend : `cd backend && pip install -r requirements-dev.txt && uvicorn app.main:app --reload`")
    if "frontend" in components:
        lines.append("- Frontend : `cd frontend && npm ci && npm run dev`")
    if "backend" in components:
        lines.append("- Pile complète : `docker compose up --build` (voir `.env.example`)")
    if "mcp" in components:
        lines.append("- Serveur MCP : `cd mcp-server && pip install -r requirements-dev.txt && python server.py`")
    if "worker" in components:
        lines.append("- Worker : `python worker/worker.py` (implémenter `handle_task`)")
    if "docs" in components:
        lines.append("- Documentation : voir `docs/`")
    lines += [
        "",
        "Le détail des briques et des branchements est dans le manifeste",
        "`.agentique-generated.json` et dans la documentation du projet",
        "d'origine (agentique-lab, `docs/modules/templates-generateur.md`).",
        "",
    ]
    return "\n".join(lines)


def generate(target: Path, name: str, components: list[str], templates: list[str]) -> list[str]:
    written: list[str] = []
    if "backend" in components:
        _copy_tree(REPO_ROOT / "backend", target / "backend", written, target)
        for extra in ("docker-compose.yml", ".env.example"):
            source = REPO_ROOT / extra
            if source.is_file():
                shutil.copy2(source, target / extra)
                written.append(extra)
    if "frontend" in components:
        _copy_tree(REPO_ROOT / "frontend", target / "frontend", written, target)
    if "mcp" in components:
        _copy_tree(REPO_ROOT / "mcp-server", target / "mcp-server", written, target)
    if "docs" in components:
        _copy_tree(REPO_ROOT / "docs", target / "docs", written, target)
    if "worker" in components:
        _write_worker(target, written)
    for template in templates:
        _copy_tree(REPO_ROOT / "templates" / template, target / "templates" / template, written, target)
    manifest = {
        "name": name,
        "generated_by": "agentique-lab/scripts/generate-project.py",
        "generator_version": GENERATOR_VERSION,
        "components": components,
        "templates": templates,
        "files": sorted(written),
    }
    (target / ".agentique-generated.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (target / "README.md").write_text(_readme(name, components, templates), encoding="utf-8")
    return sorted(written)


def _parse_csv(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Générateur de projet agentique-lab (briques optionnelles).")
    parser.add_argument("--target", type=Path, help="Dossier cible du projet généré.")
    parser.add_argument("--name", default="mon-projet", help="Nom du projet généré (défaut : mon-projet).")
    parser.add_argument(
        "--components",
        default="backend",
        help=f"Briques séparées par des virgules parmi {', '.join(COMPONENTS)} (défaut : backend).",
    )
    parser.add_argument(
        "--templates",
        default="",
        help="Templates à inclure, séparés par des virgules, ou « all » (défaut : aucun).",
    )
    parser.add_argument("--force", action="store_true", help="Autorise un dossier cible non vide.")
    parser.add_argument("--list", action="store_true", help="Liste les briques disponibles et sort.")
    args = parser.parse_args(argv)

    templates_available = available_templates()
    if args.list:
        print("Composants :", ", ".join(COMPONENTS))
        print("Templates :", ", ".join(templates_available) if templates_available else "(aucun)")
        return 0

    if args.target is None:
        parser.error("--target est requis (ou --list).")
    components = _parse_csv(args.components)
    unknown_components = [c for c in components if c not in COMPONENTS]
    if unknown_components:
        parser.error(f"Composants inconnus : {', '.join(unknown_components)} (choix : {', '.join(COMPONENTS)}).")
    if not components:
        parser.error("--components ne peut pas être vide.")
    if args.templates.strip() == "all":
        templates = templates_available
    else:
        templates = _parse_csv(args.templates)
    unknown_templates = [t for t in templates if t not in templates_available]
    if unknown_templates:
        parser.error(f"Templates inconnus : {', '.join(unknown_templates)} (voir --list).")

    target = args.target.resolve()
    if target == REPO_ROOT or REPO_ROOT in target.parents:
        print("Erreur : le dossier cible ne peut pas être le dépôt source ni un de ses sous-dossiers.", file=sys.stderr)
        return 2
    if target.exists() and any(target.iterdir()) and not args.force:
        print(f"Erreur : {target} existe et n'est pas vide (utiliser --force pour y générer quand même).", file=sys.stderr)
        return 2
    target.mkdir(parents=True, exist_ok=True)

    written = generate(target, args.name, components, templates)
    print(f"Projet « {args.name} » généré dans {target}")
    print(f"Composants : {', '.join(components)}")
    if templates:
        print(f"Templates : {', '.join(templates)}")
    print(f"Fichiers écrits : {len(written)} (+ README.md et .agentique-generated.json)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
