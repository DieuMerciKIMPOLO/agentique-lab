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
    workflow_provider: str = "local"
    mistral_workflow_name: str = "incident-analysis"
    mistral_workflow_deployment_name: str | None = None
    mistral_workflow_approval_signal: str = "human_approval"
    mistral_workflow_timeout_seconds: float = 30.0
    log_level: str = "INFO"
    log_format: str = "json"
    otel_enabled: bool = False
    otel_exporter: str = "console"
    otel_endpoint: str | None = None
    # Persistance et authentification (v0.4.0). Sans DATABASE_URL, le mode
    # mémoire historique reste actif (démarrage local et tests simples).
    database_url: str | None = None
    redis_url: str | None = None
    auth_required: bool = False
    jwt_secret: str = "secret-de-dev-fictif-a-changer"  # fictif : à remplacer en production
    jwt_expire_minutes: int = 720
    bootstrap_admin_email: str | None = None
    bootstrap_admin_password: str | None = None
    bootstrap_organization: str = "Organisation par défaut"
    # Montée en charge (v0.5.0). La file passe par Redis dès que REDIS_URL
    # est configurée (repli mémoire sinon). Quotas par organisation :
    # 0 = illimité. Le cache couvre recherches RAG et outils en lecture.
    quota_max_queued_per_org: int = 100
    quota_max_concurrent_per_org: int = 10
    cache_enabled: bool = True
    cache_ttl_seconds: int = 120
    embedding_provider: str = "local"
    embedding_dimension: int = 256
    vector_store: str = "memory"
    rag_hybrid_alpha: float = 0.5
    # Voix serveur (v0.6.0) : ports ASR/TTS derrière adaptateurs.
    # `stub` = double de démonstration étiqueté, `command` = moteur externe
    # (whisper/piper…), `disabled` = fonction désactivée proprement.
    asr_provider: str = "stub"
    asr_command: str | None = None
    tts_provider: str = "stub"
    tts_command: str | None = None
    voice_command_timeout_seconds: float = 60.0
    voice_audio_max_bytes: int = 5_000_000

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
            workflow_provider=os.getenv("WORKFLOW_PROVIDER", "local").strip().lower(),
            mistral_workflow_name=os.getenv("MISTRAL_WORKFLOW_NAME", "incident-analysis").strip()
            or "incident-analysis",
            mistral_workflow_deployment_name=os.getenv("MISTRAL_WORKFLOW_DEPLOYMENT_NAME") or None,
            mistral_workflow_approval_signal=os.getenv("MISTRAL_WORKFLOW_APPROVAL_SIGNAL", "human_approval").strip()
            or "human_approval",
            mistral_workflow_timeout_seconds=float(os.getenv("MISTRAL_WORKFLOW_TIMEOUT_SECONDS", "30")),
            log_level=os.getenv("LOG_LEVEL", "INFO").strip().upper(),
            log_format=os.getenv("LOG_FORMAT", "json").strip().lower(),
            otel_enabled=os.getenv("OTEL_ENABLED", "false").strip().lower() in {"1", "true", "yes"},
            otel_exporter=os.getenv("OTEL_EXPORTER", "console").strip().lower(),
            otel_endpoint=os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT") or None,
            database_url=os.getenv("DATABASE_URL") or None,
            redis_url=os.getenv("REDIS_URL") or None,
            auth_required=os.getenv("AUTH_REQUIRED", "false").strip().lower() in {"1", "true", "yes"},
            jwt_secret=os.getenv("JWT_SECRET", "secret-de-dev-fictif-a-changer"),
            jwt_expire_minutes=max(5, int(os.getenv("JWT_EXPIRE_MINUTES", "720"))),
            bootstrap_admin_email=os.getenv("BOOTSTRAP_ADMIN_EMAIL") or None,
            bootstrap_admin_password=os.getenv("BOOTSTRAP_ADMIN_PASSWORD") or None,
            bootstrap_organization=os.getenv("BOOTSTRAP_ORGANIZATION", "Organisation par défaut"),
            quota_max_queued_per_org=max(0, int(os.getenv("QUOTA_MAX_QUEUED_PER_ORG", "100"))),
            quota_max_concurrent_per_org=max(0, int(os.getenv("QUOTA_MAX_CONCURRENT_PER_ORG", "10"))),
            cache_enabled=os.getenv("CACHE_ENABLED", "true").strip().lower() in {"1", "true", "yes"},
            cache_ttl_seconds=max(1, int(os.getenv("CACHE_TTL_SECONDS", "120"))),
            embedding_provider=os.getenv("EMBEDDING_PROVIDER", "local").strip().lower(),
            embedding_dimension=max(16, int(os.getenv("EMBEDDING_DIMENSION", "256"))),
            vector_store=os.getenv("VECTOR_STORE", "memory").strip().lower(),
            rag_hybrid_alpha=min(1.0, max(0.0, float(os.getenv("RAG_HYBRID_ALPHA", "0.5")))),
            asr_provider=os.getenv("ASR_PROVIDER", "stub").strip().lower(),
            asr_command=os.getenv("ASR_COMMAND") or None,
            tts_provider=os.getenv("TTS_PROVIDER", "stub").strip().lower(),
            tts_command=os.getenv("TTS_COMMAND") or None,
            voice_command_timeout_seconds=max(1.0, float(os.getenv("VOICE_COMMAND_TIMEOUT_SECONDS", "60"))),
            voice_audio_max_bytes=max(1024, int(os.getenv("VOICE_AUDIO_MAX_BYTES", "5000000"))),
        )

    @property
    def mistral_configured(self) -> bool:
        return self.llm_provider == "mistral" and bool(self.mistral_api_key)

    @property
    def mistral_workflows_configured(self) -> bool:
        return self.workflow_provider == "mistral" and bool(self.mistral_api_key)
