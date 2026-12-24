from fastapi.testclient import TestClient


def test_metrics_and_observability_endpoints(client: TestClient, session_id: str) -> None:
    response = client.get("/api/health", headers={"X-Request-ID": "req_test_123"})
    assert response.status_code == 200
    assert response.headers["x-request-id"] == "req_test_123"
    assert response.headers["x-correlation-id"] == "req_test_123"

    client.post("/api/rag/search", json={"query": "workers événements", "limit": 2})
    client.post(
        "/api/tools/incident.approve_fix/invoke",
        json={"arguments": {"incident_id": "absent"}, "approved": False, "session_id": session_id},
    )

    metrics = client.get("/metrics")
    assert metrics.status_code == 200
    assert "text/plain" in metrics.headers["content-type"]
    assert 'route="/api/health"' in metrics.text
    assert "agentique_http_request_duration_seconds_bucket" in metrics.text
    assert "agentique_tool_calls_total" in metrics.text
    assert "agentique_task_queue_depth" in metrics.text

    snapshot = client.get("/api/observability")
    assert snapshot.status_code == 200
    payload = snapshot.json()
    assert payload["http"]["requests"] >= 4
    assert payload["http"]["latency"]["p95_seconds"] is not None
    assert payload["tools"]["errors"] >= 1
    assert payload["runtime"]["workers_configured"] == 1
    assert payload["tracing"]["enabled"] is False
    assert "mistral_api_key" not in snapshot.text.lower()
