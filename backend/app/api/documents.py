from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from ..models import DocumentCreate, RagAnswer, RagSearch
from ..store import stamp
from .dependencies import ContainerDep, CurrentUser, visible

router = APIRouter(tags=["RAG"])


@router.get("/api/documents")
async def list_documents(container: ContainerDep, user: CurrentUser) -> list[dict[str, Any]]:
    return [document for document in container.rag_index.list_documents() if visible(document, user)]


@router.post("/api/documents", status_code=201)
async def add_document(payload: DocumentCreate, container: ContainerDep, user: CurrentUser) -> dict[str, Any]:
    document = stamp(
        container.rag_index.add_document(
            payload.title, payload.content, payload.source, organization_id=user["organization_id"]
        )
    )
    if container.repository is not None:
        container.repository.save_document(document, payload.content)
    container.store.audit_log("document.added", {"document_id": document["id"]})
    return document


@router.post("/api/rag/search")
async def rag_search(payload: RagSearch, container: ContainerDep, user: CurrentUser) -> dict[str, Any]:
    return {"query": payload.query, "results": container.rag.search(payload.query, payload.limit)}


@router.post("/api/rag/answer")
async def rag_answer(payload: RagAnswer, container: ContainerDep, user: CurrentUser) -> dict[str, Any]:
    return await container.rag.answer(payload.query, payload.limit, payload.use_llm)
