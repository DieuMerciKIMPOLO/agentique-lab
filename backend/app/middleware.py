from __future__ import annotations

import logging
import time
import uuid

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from .observability import Observability, bind_context, log_event, safe_id


class ObservabilityMiddleware(BaseHTTPMiddleware):
    """Request ID, durée, métriques et log structuré pour chaque requête HTTP."""

    def __init__(self, app, observability: Observability) -> None:
        super().__init__(app)
        self.observability = observability

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id = safe_id(request.headers.get("x-request-id"), f"req_{uuid.uuid4().hex[:16]}")
        correlation_id = safe_id(request.headers.get("x-correlation-id"), request_id)
        started = time.perf_counter()
        status = 500
        with bind_context(request_id=request_id, correlation_id=correlation_id):
            try:
                with self.observability.tracer.span(
                    "http.request", **{"http.request.method": request.method, "url.path": request.url.path}
                ):
                    response = await call_next(request)
                status = response.status_code
            except Exception as exc:
                self.observability.record_error("http", type(exc).__name__, status)
                raise
            finally:
                duration = time.perf_counter() - started
                route = getattr(request.scope.get("route"), "path", None) or "unmatched"
                labels = {"method": request.method, "route": route, "status": str(status)}
                self.observability.metrics.inc("agentique_http_requests_total", labels)
                self.observability.metrics.observe(
                    "agentique_http_request_duration_seconds",
                    duration,
                    {"method": request.method, "route": route},
                )
                if status >= 400:
                    self.observability.record_error("http", "HttpError", status)
                log_event(
                    "http.request",
                    level=logging.WARNING if status >= 400 else logging.INFO,
                    method=request.method,
                    route=route,
                    status=status,
                    duration_ms=round(duration * 1000, 3),
                )
            response.headers["X-Request-ID"] = request_id
            response.headers["X-Correlation-ID"] = correlation_id
            return response
