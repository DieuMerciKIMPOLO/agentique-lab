from __future__ import annotations

import json
import logging
import math
import re
import time
from collections import deque
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar, Token
from datetime import UTC, datetime
from typing import Any

from .config import Settings

_context: ContextVar[dict[str, str] | None] = ContextVar("observability_context", default=None)
_SAFE_ID = re.compile(r"^[A-Za-z0-9._-]{1,128}$")
_BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30, 60)


def safe_id(value: str | None, fallback: str) -> str:
    return value if value and _SAFE_ID.fullmatch(value) else fallback


@contextmanager
def bind_context(**values: str | None) -> Iterator[None]:
    current = dict(_context.get() or {})
    current.update({key: value for key, value in values.items() if value})
    token: Token[dict[str, str] | None] = _context.set(current)
    try:
        yield
    finally:
        _context.reset(token)


def current_context() -> dict[str, str]:
    return dict(_context.get() or {})


class JsonFormatter(logging.Formatter):
    """Formate les logs en JSON sans recopier les arguments métier."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            **current_context(),
        }
        fields = getattr(record, "obs_fields", None)
        if isinstance(fields, dict):
            payload.update({key: value for key, value in fields.items() if value is not None})
        if record.exc_info and record.exc_info[0] is not None:
            payload["error_type"] = record.exc_info[0].__name__
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def configure_logging(settings: Settings) -> None:
    logger = logging.getLogger("agentique_lab")
    logger.setLevel(getattr(logging, settings.log_level, logging.INFO))
    logger.propagate = False
    for handler in list(logger.handlers):
        if getattr(handler, "_agentique_lab", False):
            logger.removeHandler(handler)
    handler = logging.StreamHandler()
    handler._agentique_lab = True  # type: ignore[attr-defined]
    if settings.log_format == "json":
        handler.setFormatter(JsonFormatter())
    else:
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    logger.addHandler(handler)


def log_event(name: str, *, level: int = logging.INFO, **fields: Any) -> None:
    logging.getLogger("agentique_lab").log(level, name, extra={"obs_fields": fields})


Labels = tuple[tuple[str, str], ...]


def _labels(values: dict[str, str]) -> Labels:
    return tuple(sorted((key, str(value)[:80]) for key, value in values.items()))


def _prom_labels(labels: Labels, extra: dict[str, str] | None = None) -> str:
    merged = dict(labels)
    merged.update(extra or {})
    if not merged:
        return ""
    escaped = [
        f'{key}="{value.replace(chr(92), chr(92) * 2).replace(chr(34), chr(92) + chr(34))}"'
        for key, value in sorted(merged.items())
    ]
    return "{" + ",".join(escaped) + "}"


class MetricsRegistry:
    """Petit registre Prometheus en mémoire, à cardinalité contrôlée par les appelants."""

    def __init__(self) -> None:
        self.counters: dict[tuple[str, Labels], float] = {}
        self.gauges: dict[tuple[str, Labels], float] = {}
        self.histograms: dict[tuple[str, Labels], deque[float]] = {}

    def inc(self, name: str, labels: dict[str, str] | None = None, amount: float = 1) -> None:
        key = (name, _labels(labels or {}))
        self.counters[key] = self.counters.get(key, 0) + amount

    def set_gauge(self, name: str, value: float, labels: dict[str, str] | None = None) -> None:
        self.gauges[(name, _labels(labels or {}))] = value

    def observe(self, name: str, value: float, labels: dict[str, str] | None = None) -> None:
        key = (name, _labels(labels or {}))
        self.histograms.setdefault(key, deque(maxlen=1000)).append(max(0.0, value))

    def counter_total(self, name: str, **match: str) -> float:
        return sum(
            value
            for (metric, labels), value in self.counters.items()
            if metric == name and all(dict(labels).get(key) == expected for key, expected in match.items())
        )

    def histogram_summary(self, name: str) -> dict[str, float | int | None]:
        values = sorted(value for (metric, _), series in self.histograms.items() if metric == name for value in series)
        if not values:
            return {"count": 0, "average_seconds": None, "p95_seconds": None}
        p95 = values[max(0, math.ceil(0.95 * len(values)) - 1)]
        return {
            "count": len(values),
            "average_seconds": round(sum(values) / len(values), 6),
            "p95_seconds": round(p95, 6),
        }

    def render_prometheus(self) -> str:
        lines: list[str] = []
        for name in sorted({metric for metric, _ in self.counters}):
            lines += [f"# TYPE {name} counter"]
            lines += [
                f"{name}{_prom_labels(labels)} {value:g}"
                for (metric, labels), value in sorted(self.counters.items())
                if metric == name
            ]
        for name in sorted({metric for metric, _ in self.gauges}):
            lines += [f"# TYPE {name} gauge"]
            lines += [
                f"{name}{_prom_labels(labels)} {value:g}"
                for (metric, labels), value in sorted(self.gauges.items())
                if metric == name
            ]
        for name in sorted({metric for metric, _ in self.histograms}):
            lines += [f"# TYPE {name} histogram"]
            for (metric, labels), series in sorted(self.histograms.items()):
                if metric != name:
                    continue
                for bucket in _BUCKETS:
                    count = sum(value <= bucket for value in series)
                    lines.append(f"{name}_bucket{_prom_labels(labels, {'le': str(bucket)})} {count}")
                lines.append(f"{name}_bucket{_prom_labels(labels, {'le': '+Inf'})} {len(series)}")
                lines.append(f"{name}_sum{_prom_labels(labels)} {sum(series):.6f}")
                lines.append(f"{name}_count{_prom_labels(labels)} {len(series)}")
        return "\n".join(lines) + "\n"


class Tracer:
    """OpenTelemetry optionnel : no-op propre si désactivé ou non installé."""

    def __init__(self, settings: Settings) -> None:
        self.enabled = False
        self.exporter = settings.otel_exporter
        self.reason: str | None = "désactivé"
        self._tracer: Any = None
        if settings.otel_enabled:
            self._configure(settings)

    def _configure(self, settings: Settings) -> None:
        try:
            from opentelemetry import trace
            from opentelemetry.sdk.resources import Resource
            from opentelemetry.sdk.trace import TracerProvider
            from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter, SimpleSpanProcessor

            if settings.otel_exporter == "otlp":
                from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

                exporter: Any = OTLPSpanExporter(endpoint=settings.otel_endpoint or None)
                processor: Any = BatchSpanProcessor(exporter)
            else:
                processor = SimpleSpanProcessor(ConsoleSpanExporter())
            provider = TracerProvider(resource=Resource.create({"service.name": settings.app_name}))
            provider.add_span_processor(processor)
            trace.set_tracer_provider(provider)
            self._tracer = trace.get_tracer("agentique-lab")
            self.enabled = True
            self.reason = None
        except Exception as exc:  # dépendance optionnelle : ne jamais casser le mode local
            self.reason = f"indisponible: {type(exc).__name__}"
            log_event("tracing.unavailable", level=logging.WARNING, error_type=type(exc).__name__)

    @contextmanager
    def span(self, name: str, **attributes: str | int | float | bool | None) -> Iterator[None]:
        if not self.enabled or self._tracer is None:
            yield
            return
        clean = {key: value for key, value in attributes.items() if value is not None}
        with self._tracer.start_as_current_span(name, attributes=clean):
            yield

    @property
    def status(self) -> dict[str, Any]:
        return {"enabled": self.enabled, "exporter": self.exporter if self.enabled else None, "reason": self.reason}


class Observability:
    def __init__(self, settings: Settings) -> None:
        configure_logging(settings)
        self.metrics = MetricsRegistry()
        self.tracer = Tracer(settings)
        self.started_at = time.monotonic()
        self.recent_errors: deque[dict[str, Any]] = deque(maxlen=50)

    def record_error(self, source: str, error_type: str, status: str | int | None = None) -> None:
        self.recent_errors.append(
            {
                "timestamp": datetime.now(UTC).isoformat(),
                "source": source,
                "error_type": error_type,
                "status": status,
                **current_context(),
            }
        )

    def snapshot(self, runtime: dict[str, Any]) -> dict[str, Any]:
        m = self.metrics
        http_total = m.counter_total("agentique_http_requests_total")
        http_errors = sum(
            value
            for (name, labels), value in m.counters.items()
            if name == "agentique_http_requests_total" and int(dict(labels).get("status", "0")) >= 400
        )
        return {
            "status": "ok",
            "uptime_seconds": round(time.monotonic() - self.started_at, 3),
            "tracing": self.tracer.status,
            "http": {
                "requests": int(http_total),
                "errors": int(http_errors),
                "error_rate": round(http_errors / http_total, 6) if http_total else 0,
                "latency": m.histogram_summary("agentique_http_request_duration_seconds"),
            },
            "tasks": {
                "completed": int(m.counter_total("agentique_tasks_total", status="completed")),
                "failed": int(m.counter_total("agentique_tasks_total", status="failed")),
                "cancelled": int(m.counter_total("agentique_tasks_total", status="cancelled")),
                "retries": int(m.counter_total("agentique_task_retries_total")),
                "quota_rejections": int(m.counter_total("agentique_task_quota_rejections_total")),
                "latency": m.histogram_summary("agentique_task_duration_seconds"),
            },
            "cache": {
                "hits": int(m.counter_total("agentique_cache_total", status="hit")),
                "misses": int(m.counter_total("agentique_cache_total", status="miss")),
            },
            "llm": {
                "calls": int(m.counter_total("agentique_llm_calls_total")),
                "fallbacks": int(m.counter_total("agentique_llm_calls_total", status="fallback")),
                "latency": m.histogram_summary("agentique_llm_duration_seconds"),
            },
            "tools": {
                "calls": int(m.counter_total("agentique_tool_calls_total")),
                "errors": int(
                    m.counter_total("agentique_tool_calls_total", status="error")
                    + m.counter_total("agentique_tool_calls_total", status="approval_required")
                    + m.counter_total("agentique_tool_calls_total", status="not_found")
                ),
                "latency": m.histogram_summary("agentique_tool_duration_seconds"),
            },
            "websocket": {
                "active_connections": runtime["websocket_connections"],
                "messages": int(m.counter_total("agentique_websocket_messages_total")),
            },
            "runtime": runtime,
            "recent_errors": list(reversed(self.recent_errors))[:10],
        }
