from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api import auth, documents, incidents, system, tasks, tools, websocket, workflows
from .config import Settings
from .middleware import ObservabilityMiddleware
from .state import build_container


def create_app(settings: Settings | None = None) -> FastAPI:
    container = build_container(settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        await container.orchestrator.start()
        yield
        await container.orchestrator.stop()

    app = FastAPI(
        title="agentique-lab API",
        version="0.6.0",
        description=("Prototype open source : incidents data, harness vocal asynchrone, RAG et outils de type MCP."),
        lifespan=lifespan,
    )
    app.state.container = container
    app.add_middleware(ObservabilityMiddleware, observability=container.observability)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(container.settings.cors_origins),
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    for router in (
        auth.router,
        system.router,
        tasks.router,
        incidents.router,
        documents.router,
        tools.router,
        websocket.router,
        workflows.router,
    ):
        app.include_router(router)
    return app


app = create_app()
