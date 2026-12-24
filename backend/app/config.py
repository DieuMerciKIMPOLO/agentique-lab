from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    app_name: str = "agentique-lab"
    cors_origins: tuple[str, ...] = ("http://localhost:5173", "http://127.0.0.1:5173")
    worker_count: int = 2
    task_timeout_seconds: float = 30.0
    llm_provider: str = "local"
    mistral_api_key: str | None = None
    mistral_model: str = "mistral-small-latest"
    mistral_base_url: str = "https://api.mistral.ai/v1"
    mistral_timeout_seconds: float = 20.0
    log_level: str = "INFO"
    log_format: str = "json"
    otel_enabled: bool = False
    otel_exporter: str = "console"
    otel_endpoint: str | None = None

    @classmethod
    def from_env(cls) -> Settings:
        origins = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
        return cls(
            cors_origins=tuple(item.strip() for item in origins.split(",") if item.strip()),
            worker_count=max(1, min(8, int(os.getenv("WORKER_COUNT", "2")))),
            task_timeout_seconds=float(os.getenv("TASK_TIMEOUT_SECONDS", "30")),
            llm_provider=os.getenv("LLM_PROVIDER", "local").strip().lower(),
            mistral_api_key=os.getenv("MISTRAL_API_KEY") or None,
            mistral_model=os.getenv("MISTRAL_MODEL", "mistral-small-latest"),
            mistral_base_url=os.getenv("MISTRAL_BASE_URL", "https://api.mistral.ai/v1").rstrip("/"),
            mistral_timeout_seconds=float(os.getenv("MISTRAL_TIMEOUT_SECONDS", "20")),
            log_level=os.getenv("LOG_LEVEL", "INFO").strip().upper(),
            log_format=os.getenv("LOG_FORMAT", "json").strip().lower(),
            otel_enabled=os.getenv("OTEL_ENABLED", "false").strip().lower() in {"1", "true", "yes"},
            otel_exporter=os.getenv("OTEL_EXPORTER", "console").strip().lower(),
            otel_endpoint=os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT") or None,
        )

    @property
    def mistral_configured(self) -> bool:
        return self.llm_provider == "mistral" and bool(self.mistral_api_key)
