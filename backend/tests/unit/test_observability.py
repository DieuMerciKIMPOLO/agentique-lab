import json
import logging

from app.config import Settings
from app.observability import JsonFormatter, MetricsRegistry, Observability, bind_context, safe_id


def test_metrics_prometheus_and_p95() -> None:
    metrics = MetricsRegistry()
    metrics.inc("agentique_http_requests_total", {"method": "GET", "route": "/api/health", "status": "200"})
    metrics.set_gauge("agentique_task_queue_depth", 3)
    for value in (0.01, 0.02, 0.03, 0.04, 1.0):
        metrics.observe("agentique_http_request_duration_seconds", value, {"method": "GET", "route": "/api/health"})

    rendered = metrics.render_prometheus()
    assert 'agentique_http_requests_total{method="GET",route="/api/health",status="200"} 1' in rendered
    assert "agentique_task_queue_depth 3" in rendered
    assert 'le="+Inf"' in rendered
    summary = metrics.histogram_summary("agentique_http_request_duration_seconds")
    assert summary["count"] == 5
    assert summary["p95_seconds"] == 1.0


def test_json_log_contains_context_without_business_payload() -> None:
    record = logging.LogRecord("agentique_lab", logging.INFO, __file__, 1, "http.request", (), None)
    record.obs_fields = {"route": "/api/health", "status": 200}  # type: ignore[attr-defined]
    with bind_context(request_id="req_123", correlation_id="corr_123"):
        payload = json.loads(JsonFormatter().format(record))
    assert payload["request_id"] == "req_123"
    assert payload["correlation_id"] == "corr_123"
    assert payload["route"] == "/api/health"
    assert "prompt" not in payload


def test_safe_id_and_tracing_noop_by_default() -> None:
    assert safe_id("req-123_abc", "fallback") == "req-123_abc"
    assert safe_id("bad id with spaces", "fallback") == "fallback"
    observability = Observability(Settings())
    assert observability.tracer.enabled is False
    with observability.tracer.span("test.span", **{"safe": "value"}):
        pass
    snapshot = observability.snapshot(
        {
            "workers_configured": 2,
            "workers_active": 2,
            "queue_depth": 0,
            "tasks_running": 0,
            "websocket_connections": 0,
        }
    )
    assert snapshot["http"]["requests"] == 0
    assert snapshot["tracing"]["enabled"] is False
