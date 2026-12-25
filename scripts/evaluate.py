#!/usr/bin/env python3
"""Évaluation qualité reproductible d'agentique-lab (v0.6.0).

Exécute le jeu de scénarios versionné (`evaluation/scenarios.json`) contre
les services locaux déterministes et écrit un rapport JSON : taux de
réussite des tâches, pertinence des citations RAG, latences. Le code de
sortie est non nul si un seuil plancher n'est pas atteint.

Usage :
    python3 scripts/evaluate.py [--scenarios evaluation/scenarios.json]
                                [--output evaluation-report.json]
                                [--min-success-rate 0.9]

Aucun réseau ni fournisseur externe : l'évaluation est rejouable à
l'identique sur n'importe quelle machine. Voir docs/modules/evaluation.md.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.evaluation import DEFAULT_THRESHOLDS, run_evaluation  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Évaluation qualité agentique-lab")
    parser.add_argument("--scenarios", default=str(ROOT / "evaluation" / "scenarios.json"))
    parser.add_argument("--output", default=str(ROOT / "evaluation-report.json"))
    parser.add_argument("--min-success-rate", type=float, default=DEFAULT_THRESHOLDS["success_rate"])
    args = parser.parse_args()

    scenarios = json.loads(Path(args.scenarios).read_text(encoding="utf-8"))
    thresholds = {**DEFAULT_THRESHOLDS, "success_rate": args.min_success_rate}
    report = run_evaluation(scenarios, thresholds)
    Path(args.output).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    metrics = report["metrics"]
    print(
        f"Scénarios : {metrics['scenarios']} | réussite {metrics['success_rate']:.0%} "
        f"(incidents {metrics['incident_accuracy']:.0%}, RAG {metrics['rag_relevance']:.0%}) | "
        f"latence moyenne {metrics['latency_mean_ms']:.1f} ms, p95 {metrics['latency_p95_ms']:.1f} ms"
    )
    print(f"Rapport : {args.output}")
    if not report["passed"]:
        print("ÉCHEC : un seuil plancher n'est pas atteint.", file=sys.stderr)
        return 1
    print("Seuils planchers respectés.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
