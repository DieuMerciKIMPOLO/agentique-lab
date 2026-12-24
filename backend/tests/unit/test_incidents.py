from app.incidents import analyze_incident


def test_incident_oom_has_evidence_and_approval() -> None:
    result = analyze_incident("Job PySpark", "Lost executor 7\njava.lang.OutOfMemoryError: Java heap space")
    assert result["category"] == "spark_executor_oom"
    assert result["confidence"] >= 0.9
    assert result["evidence"]
    assert result["requires_human_approval"] is True
    assert result["validation_plan"]


def test_incident_schema_mismatch_is_recognized() -> None:
    result = analyze_incident("Bronze vers silver", "AnalysisException: cannot resolve 'customer_id'")
    assert result["category"] == "schema_mismatch"
    assert "contrat de données" in result["proposed_fix"]


def test_unknown_incident_stays_prudent() -> None:
    result = analyze_incident("Signal faible", "Le job est plus lent que d'habitude")
    assert result["category"] == "unknown"
    assert result["confidence"] == 0.35
    assert result["status"] == "awaiting_approval"
