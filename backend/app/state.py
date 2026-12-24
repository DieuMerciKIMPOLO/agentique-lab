from __future__ import annotations

from dataclasses import dataclass

from .config import Settings
from .handlers import build_handlers
from .llm import LlmService
from .observability import Observability
from .orchestrator import Orchestrator
from .rag import RagIndex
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


def build_container(settings: Settings | None = None) -> Container:
    settings = settings or Settings.from_env()
    store = Store()
    rag_index = RagIndex(seed=True)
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
    )
