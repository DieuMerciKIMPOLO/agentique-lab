from __future__ import annotations

from dataclasses import dataclass

from .config import Settings
from .handlers import build_handlers
from .llm import LlmService
from .orchestrator import Orchestrator
from .rag import RagIndex
from .services.incident_service import IncidentService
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
    rag: RagService
    voice: VoiceService
    orchestrator: Orchestrator
    tools: ToolRegistry


def build_container(settings: Settings | None = None) -> Container:
    settings = settings or Settings.from_env()
    store = Store()
    rag_index = RagIndex(seed=True)
    llm = LlmService(settings)
    incidents = IncidentService(store, llm)
    rag = RagService(rag_index, llm)
    voice = VoiceService(settings, llm)
    orchestrator = Orchestrator(store, build_handlers(incidents, rag), worker_count=settings.worker_count)
    tools = build_tool_registry(store, rag_index, incidents)
    return Container(settings, store, rag_index, llm, incidents, rag, voice, orchestrator, tools)
