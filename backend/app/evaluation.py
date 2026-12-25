"""Harnais d'évaluation qualité reproductible (v0.6.0).

Exécute un jeu de scénarios versionné (analyses d'incidents et questions
RAG) contre les services locaux déterministes, et produit des métriques
comparables d'une version à l'autre :

- `incident_accuracy` : catégorie d'incident correctement identifiée ;
- `rag_relevance` : document attendu présent dans les premiers résultats ;
- `success_rate` : part de scénarios réussis, tous types confondus ;
- latences moyenne et p95 par scénario.

Le harnais tourne en processus, sans réseau ni fournisseur externe :
`scripts/evaluate.py` l'expose en ligne de commande et le test
d'intégration `test_evaluation.py` le fait tourner avec des seuils
planchers anti-régression. Voir docs/modules/evaluation.md.
"""

from __future__ import annotations

import time
from typing import Any

from .config import Settings
from .state import Container, build_container

DEFAULT_THRESHOLDS: dict[str, float] = {
    "success_rate": 0.9,
    "incident_accuracy": 0.9,
    "rag_relevance": 0.9,
}


def _evaluate_incident(container: Container, scenario: dict[str, Any]) -> tuple[bool, dict[str, Any]]:
    payload = scenario["input"]
    incident = container.incidents.create(str(payload.get("title", "Incident data")), str(payload["logs"]))
    expected = scenario["expected"]
    category_ok = incident["category"] == expected["category"]
    confidence_ok = incident["confidence"] >= float(expected.get("min_confidence", 0.0))
    detail = {
        "category": incident["category"],
        "expected_category": expected["category"],
        "confidence": incident["confidence"],
    }
    return category_ok and confidence_ok, detail


def _evaluate_rag(container: Container, scenario: dict[str, Any]) -> tuple[bool, dict[str, Any]]:
    payload = scenario["input"]
    limit = int(payload.get("limit", 3))
    results = container.rag.search(str(payload["query"]), limit)
    expected_titles = scenario["expected"]["any_of_titles"]
    titles = [result["title"] for result in results]
    relevant = any(title in expected_titles for title in titles)
    cited = sum(1 for result in results if result.get("source"))
    detail = {
        "titles": titles,
        "expected_any_of": expected_titles,
        "citations_with_source": cited,
        "citations_total": len(results),
    }
    return relevant, detail


def _percentile(values: list[float], ratio: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, int(ratio * len(ordered)))
    return ordered[index]


def run_evaluation(
    scenarios: list[dict[str, Any]],
    thresholds: dict[str, float] | None = None,
    container: Container | None = None,
) -> dict[str, Any]:
    """Exécute les scénarios et retourne le rapport complet (JSON-sérialisable)."""
    thresholds = {**DEFAULT_THRESHOLDS, **(thresholds or {})}
    container = container or build_container(Settings(llm_provider="local", worker_count=1))
    results: list[dict[str, Any]] = []
    latencies: list[float] = []
    for scenario in scenarios:
        started = time.perf_counter()
        if scenario["kind"] == "incident":
            success, detail = _evaluate_incident(container, scenario)
        elif scenario["kind"] == "rag":
            success, detail = _evaluate_rag(container, scenario)
        else:
            raise ValueError(f"Type de scénario inconnu : {scenario['kind']!r}")
        latency_ms = (time.perf_counter() - started) * 1000.0
        latencies.append(latency_ms)
        results.append(
            {
                "id": scenario["id"],
                "kind": scenario["kind"],
                "success": success,
                "latency_ms": round(latency_ms, 3),
                "detail": detail,
            }
        )

    def rate(kind: str) -> float:
        subset = [result for result in results if result["kind"] == kind]
        return sum(1 for result in subset if result["success"]) / len(subset) if subset else 1.0

    metrics = {
        "scenarios": len(results),
        "success_rate": sum(1 for result in results if result["success"]) / len(results) if results else 0.0,
        "incident_accuracy": rate("incident"),
        "rag_relevance": rate("rag"),
        "latency_mean_ms": round(sum(latencies) / len(latencies), 3) if latencies else 0.0,
        "latency_p95_ms": round(_percentile(latencies, 0.95), 3),
    }
    passed = all(metrics[key] >= thresholds[key] for key in thresholds)
    return {"metrics": metrics, "thresholds": thresholds, "passed": passed, "results": results}
