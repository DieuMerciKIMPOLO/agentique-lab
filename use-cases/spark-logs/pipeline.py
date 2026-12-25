"""Pipeline du cas d'usage : source de logs → classification → cœur.

Enchaînement, pour chaque journal fourni par la `LogSource` configurée :

1. **classification par bloc** (`classify.py`) — Mistral si une clé est
   présente, repli local sinon : niveau, type d'erreur, correctif ;
2. **soumission au cœur** (option `--submit`) : le journal complet est
   envoyé à `POST /api/incidents/analyze` du backend agentique-lab, avec
   enrichissement LLM demandé. L'incident créé reste en statut
   `awaiting_approval` : **aucune décision n'est prise ici**, un humain
   approuve ou rejette ensuite (interface ou API d'approbation) ;
3. **rapport** : si la source fournit des étiquettes (scénarios Spark),
   le diagnostic est comparé à l'incident attendu — c'est la matière de
   l'évaluation.

Exécution : `python3 pipeline.py [--submit] [--strict] [--out rapport.json]`
Configuration : voir `.env.example` (`LOG_SOURCE_*`, `AGENTIQUE_API_URL`,
`AGENTIQUE_API_TOKEN`, `MISTRAL_*`).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import asdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from classify import classify_document  # noqa: E402
from log_source import LogSource, build_log_source  # noqa: E402

Submitter = Callable[[str, str], dict]

MAX_SUBMIT_CHARS = 60_000


def submit_to_backend(api_url: str, token: str = "") -> Submitter:
    """Fabrique le connecteur de soumission vers l'API du cœur."""

    def _submit(title: str, logs: str) -> dict:
        payload = {"title": title, "logs": logs[:MAX_SUBMIT_CHARS], "enrich_with_llm": True}
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        request = urllib.request.Request(
            f"{api_url.rstrip('/')}/api/incidents/analyze",
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310 - URL du cœur, configuration explicite
            return json.loads(response.read().decode("utf-8"))

    return _submit


def _label_verdict(labels: dict, incident: dict | None, counts: dict[str, int]) -> dict:
    """Compare le résultat aux étiquettes du scénario, quand elles existent."""
    checks: dict[str, bool | None] = {"category": None, "level": None, "outcome": None}
    expected_category = labels.get("expected_category")
    if expected_category and incident is not None:
        checks["category"] = incident.get("category") == expected_category
    expected_level = labels.get("expected_level")
    if expected_level:
        if expected_level == "error":
            checks["level"] = counts.get("error", 0) > 0
        elif expected_level == "warning":
            checks["level"] = counts.get("warning", 0) > 0 or counts.get("error", 0) > 0
        elif expected_level == "none":
            checks["level"] = counts.get("error", 0) == 0 and counts.get("warning", 0) == 0
    expected_outcome = labels.get("expected_outcome")
    if expected_outcome and incident is not None:
        if expected_outcome == "error":
            checks["outcome"] = incident.get("category") not in (None, "unknown")
        elif expected_outcome == "success":
            checks["outcome"] = counts.get("error", 0) == 0
    evaluated = [value for value in checks.values() if value is not None]
    verdict = None if not evaluated else all(evaluated)
    return {"checks": checks, "match": verdict}


def run_pipeline(
    source: LogSource,
    *,
    submitter: Submitter | None = None,
    env: Mapping[str, str] | None = None,
) -> dict:
    """Exécute le pipeline complet et retourne le rapport structuré."""
    config = os.environ if env is None else env
    entries = []
    for document in source.list_documents():
        classification = classify_document(document.text, env=config)
        counts = classification.counts()
        incident = None
        if submitter is not None:
            incident = submitter(document.title, document.text)
        entries.append(
            {
                "source_id": document.source_id,
                "title": document.title,
                "origin": document.origin,
                "labels": document.labels,
                "classification": {
                    "engine": classification.engine,
                    "fallback_used": classification.fallback_used,
                    "fallback_reason": classification.fallback_reason,
                    "counts": counts,
                    "blocks": [asdict(block) for block in classification.blocks],
                },
                "incident": (
                    {
                        "id": incident.get("id"),
                        "category": incident.get("category"),
                        "diagnosis": incident.get("diagnosis"),
                        "confidence": incident.get("confidence"),
                        "status": incident.get("status"),
                        "requires_human_approval": incident.get("requires_human_approval"),
                    }
                    if incident is not None
                    else None
                ),
                "verdict": _label_verdict(document.labels, incident, counts),
            }
        )
    matched = sum(1 for entry in entries if entry["verdict"]["match"] is True)
    mismatched = sum(1 for entry in entries if entry["verdict"]["match"] is False)
    return {
        "source": source.name,
        "documents": entries,
        "summary": {"total": len(entries), "matched": matched, "mismatched": mismatched},
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pipeline d'analyse des logs du cas d'usage spark-logs.")
    parser.add_argument("--submit", action="store_true", help="Soumettre chaque journal au cœur (/api/incidents/analyze).")
    parser.add_argument("--strict", action="store_true", help="Code de sortie 1 si un scénario étiqueté diverge.")
    parser.add_argument("--out", default="", help="Chemin du rapport JSON à écrire (défaut : stdout).")
    args = parser.parse_args(argv)

    source = build_log_source()
    submitter = None
    if args.submit:
        submitter = submit_to_backend(
            os.environ.get("AGENTIQUE_API_URL", "http://localhost:8000"),
            os.environ.get("AGENTIQUE_API_TOKEN", ""),
        )
    report = run_pipeline(source, submitter=submitter)
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).write_text(rendered + "\n", encoding="utf-8")
    else:
        print(rendered)
    if args.strict and report["summary"]["mismatched"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
