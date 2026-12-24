"""Harnais d'évaluation (v0.6.0) : le jeu de scénarios versionné doit
rester au-dessus des seuils planchers — garde-fou anti-régression."""

from __future__ import annotations

import json
from pathlib import Path

from app.evaluation import run_evaluation

SCENARIOS_PATH = Path(__file__).resolve().parents[3] / "evaluation" / "scenarios.json"


def test_bundled_scenarios_pass_thresholds() -> None:
    scenarios = json.loads(SCENARIOS_PATH.read_text(encoding="utf-8"))
    assert len(scenarios) >= 8
    report = run_evaluation(scenarios)
    assert report["passed"], report
    # Moteurs locaux déterministes : le jeu versionné doit passer en entier.
    assert report["metrics"]["success_rate"] == 1.0
    assert report["metrics"]["incident_accuracy"] == 1.0
    assert report["metrics"]["rag_relevance"] == 1.0
    assert report["metrics"]["latency_p95_ms"] >= report["metrics"]["latency_mean_ms"] >= 0


def test_evaluation_report_is_structured() -> None:
    scenarios = json.loads(SCENARIOS_PATH.read_text(encoding="utf-8"))
    report = run_evaluation(scenarios[:1])
    result = report["results"][0]
    assert result["id"] == scenarios[0]["id"]
    assert result["kind"] == "incident"
    assert result["detail"]["category"] == scenarios[0]["expected"]["category"]
    json.dumps(report)  # Le rapport doit rester JSON-sérialisable.
