from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field

from sqlalchemy.exc import OperationalError

from .auth import AuthService
from .cache import MemoryCache, RedisCache, build_cache
from .config import Settings
from .db import build_engine
from .embeddings import build_embedder
from .handlers import build_handlers
from .llm import LlmService
from .observability import Observability
from .orchestrator import Orchestrator
from .rag import RagIndex
from .repository import Repository
from .services.incident_service import IncidentService
from .services.incident_workflow_service import IncidentWorkflowService
from .services.rag_service import RagService
from .services.voice_service import VoiceService
from .store import Store
from .task_queue import TaskQueue, build_task_queue
from .tool_factory import build_tool_registry
from .tools import ToolRegistry
from .vector_store import build_vector_store


@dataclass
class Container:
    """Point unique d'assemblage des dépendances de l'application."""

    settings: Settings
    store: Store
    rag_index: RagIndex
    llm: LlmService
    incidents: IncidentService
    incident_workflows: IncidentWorkflowService
    rag: RagService
    voice: VoiceService
    orchestrator: Orchestrator
    tools: ToolRegistry
    observability: Observability
    task_queue: TaskQueue
    websocket_connections: int = 0
    repository: Repository | None = None
    auth: AuthService | None = None
    cache: MemoryCache | RedisCache = field(default_factory=MemoryCache)


logger = logging.getLogger(__name__)


def _is_connection_failure(exc: OperationalError) -> bool:
    """Vrai si l'erreur est un échec de connexion transitoire.

    Les refus d'authentification PostgreSQL sont définitifs : inutile de
    réessayer. À la connexion, psycopg les remonte sans SQLSTATE exploitable,
    d'où la détection sur le message serveur (en plus du SQLSTATE classe 28
    pour les erreurs survenant après connexion). Les autres échecs (serveur
    injoignable, connexion refusée pendant l'initialisation du conteneur
    PostgreSQL…) peuvent être transitoires.
    """
    if "password authentication failed" in str(exc):
        return False
    orig = getattr(exc, "orig", None)
    pgcode = getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)
    if pgcode is not None:
        return not pgcode.startswith("28")
    return True


def _build_repository(database_url: str, attempts: int = 30, delay_seconds: float = 2.0) -> Repository:
    """Crée le repository en réessayant les échecs de connexion transitoires."""
    engine = build_engine(database_url)
    for attempt in range(1, attempts + 1):
        try:
            return Repository(engine)
        except OperationalError as exc:
            if attempt == attempts or not _is_connection_failure(exc):
                raise
            logger.warning(
                "Base de données injoignable (tentative %d/%d), nouvel essai dans %.0fs",
                attempt,
                attempts,
                delay_seconds,
            )
            time.sleep(delay_seconds)
    raise RuntimeError("Création du repository impossible")  # pragma: no cover


def build_container(settings: Settings | None = None) -> Container:
    settings = settings or Settings.from_env()
    repository: Repository | None = None
    if settings.database_url:
        repository = _build_repository(settings.database_url)
    store = Store(repository)
    cache = build_cache(settings.redis_url)
    rag_index = RagIndex(
        seed=True,
        embedder=build_embedder(settings.embedding_provider, settings.embedding_dimension),
        vector_store=build_vector_store(settings.vector_store),
        hybrid_alpha=settings.rag_hybrid_alpha,
    )
    if repository is not None:
        # Reprise après redémarrage : l'état et les documents persistent.
        store.load_all_persisted()
        _load_persisted_documents(repository, rag_index)
        _bootstrap_admin(settings, repository)
    observability = Observability(settings)
    llm = LlmService(settings, observability=observability)
    incidents = IncidentService(store, llm, observability)
    incident_workflows = IncidentWorkflowService(settings, store, incidents, observability=observability)
    rag = RagService(
        rag_index,
        llm,
        observability,
        cache=cache,
        cache_enabled=settings.cache_enabled,
        cache_ttl_seconds=settings.cache_ttl_seconds,
    )
    voice = VoiceService(settings, llm)
    task_queue = build_task_queue(settings.redis_url)
    orchestrator = Orchestrator(
        store,
        build_handlers(incidents, rag),
        worker_count=settings.worker_count,
        observability=observability,
        queue=task_queue,
        quota_max_queued_per_org=settings.quota_max_queued_per_org,
        quota_max_concurrent_per_org=settings.quota_max_concurrent_per_org,
    )
    tools = build_tool_registry(
        store,
        rag,
        incidents,
        observability,
        cache=cache,
        cache_enabled=settings.cache_enabled,
        cache_ttl_seconds=settings.cache_ttl_seconds,
    )
    auth = AuthService(repository, settings.jwt_secret, settings.jwt_expire_minutes)
    return Container(
        settings,
        store,
        rag_index,
        llm,
        incidents,
        incident_workflows,
        rag,
        voice,
        orchestrator,
        tools,
        observability,
        task_queue=task_queue,
        repository=repository,
        auth=auth,
        cache=cache,
    )


def _load_persisted_documents(repository: Repository, rag_index: RagIndex) -> None:
    """Réindexe les documents RAG persistés, toutes organisations confondues.

    Chaque document est réindexé avec son organisation : la recherche
    filtre ensuite les fragments par organisation (v0.5.0).
    """
    from sqlalchemy import select

    from .db import Organization

    with repository._sessions() as session:
        organization_ids = [row[0] for row in session.execute(select(Organization.id)).all()]
    known = {document["id"] for document in rag_index.list_documents()}
    for organization_id in ["local", *organization_ids]:
        for document in repository.list_documents(organization_id):
            if document["id"] in known:
                continue
            added = rag_index.add_document(
                document["title"], document["content"], document["source"], organization_id=organization_id
            )
            # Conserver l'identifiant persisté pour la cohérence des citations.
            rag_index.documents[document["id"]] = rag_index.documents.pop(added["id"])
            rag_index.documents[document["id"]]["id"] = document["id"]
            rag_index.documents[document["id"]]["organization_id"] = organization_id
            for chunk in rag_index.chunks:
                if chunk["document_id"] == added["id"]:
                    chunk["document_id"] = document["id"]
                    chunk["id"] = chunk["id"].replace(added["id"], document["id"], 1)
            known.add(document["id"])


def _bootstrap_admin(settings: Settings, repository: Repository) -> None:
    """Crée le compte administrateur initial si les variables BOOTSTRAP_* sont définies."""
    if not settings.bootstrap_admin_email or not settings.bootstrap_admin_password:
        return
    if repository.get_user_by_email(settings.bootstrap_admin_email) is not None:
        return
    auth = AuthService(repository, settings.jwt_secret, settings.jwt_expire_minutes)
    auth.register(
        settings.bootstrap_admin_email,
        settings.bootstrap_admin_password,
        settings.bootstrap_organization,
    )
