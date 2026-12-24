from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from ..models import DocumentCreate, RagAnswer, RagSearch
from .dependencies import ContainerDep

router = APIRouter(tags=["RAG"])


@router.get("/api/documents")
async def list_documents(container: ContainerDep) -> list[dict[str, Any]]:
    return container.rag_index.list_documents()


@router.post("/api/documents", status_code=201)
async def add_document(payload: DocumentCreate, container: ContainerDep) -> dict[str, Any]:
    document = container.rag_index.add_document(payload.title, payload.content, payload.source)
    container.store.audit_log("document.added", {"document_id": document["id"]})
    return document


@router.post("/api/rag/search")
async def rag_search(payload: RagSearch, container: ContainerDep) -> dict[str, Any]:
    return {"query": payload.query, "results": container.rag.search(payload.query, payload.limit)}


@router.post("/api/rag/answer")
async def rag_answer(payload: RagAnswer, container: ContainerDep) -> dict[str, Any]:
    return await container.rag.answer(payload.query, payload.limit, payload.use_llm)
