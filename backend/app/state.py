from __future__ import annotations

from dataclasses import dataclass, field

from .auth import AuthService
from .cache import MemoryCache, RedisCache, build_cache
from .config import Settings
from .db import build_engine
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
from .tool_factory import build_tool_registry
from .tools import ToolRegistry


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
    websocket_connections: int = 0
    repository: Repository | None = None
    auth: AuthService | None = None
    cache: MemoryCache | RedisCache = field(default_factory=MemoryCache)


def build_container(settings: Settings | None = None) -> Container:
    settings = settings or Settings.from_env()
    repository: Repository | None = None
    if settings.database_url:
        repository = Repository(build_engine(settings.database_url))
    store = Store(repository)
    rag_index = RagIndex(seed=True)
    if repository is not None:
        # Reprise après redémarrage : l'état et les documents persistent.
        store.load_all_persisted()
        _load_persisted_documents(repository, rag_index)
        _bootstrap_admin(settings, repository)
    observability = Observability(settings)
    llm = LlmService(settings, observability=observability)
    incidents = IncidentService(store, llm, observability)
    incident_workflows = IncidentWorkflowService(settings, store, incidents, observability=observability)
    rag = RagService(rag_index, llm, observability)
    voice = VoiceService(settings, llm)
    orchestrator = Orchestrator(
        store, build_handlers(incidents, rag), worker_count=settings.worker_count, observability=observability
    )
    tools = build_tool_registry(store, rag_index, incidents, observability)
    auth = AuthService(repository, settings.jwt_secret, settings.jwt_expire_minutes)
    cache = build_cache(settings.redis_url)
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
        repository=repository,
        auth=auth,
        cache=cache,
    )


def _load_persisted_documents(repository: Repository, rag_index: RagIndex) -> None:
    """Réindexe les documents RAG persistés, toutes organisations confondues.

    L'isolation est appliquée à la lecture API (filtrage par organisation) ;
    l'index TF-IDF reste un index de démonstration mono-processus.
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
            added = rag_index.add_document(document["title"], document["content"], document["source"])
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
