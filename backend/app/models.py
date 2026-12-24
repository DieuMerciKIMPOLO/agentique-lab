from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class SessionCreate(BaseModel):
    title: str = Field(default="Session de démonstration", min_length=1, max_length=120)


class TaskCreate(BaseModel):
    type: Literal["demo_long", "incident_analysis", "rag_search", "rag_answer"]
    session_id: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)
    max_retries: int = Field(default=1, ge=0, le=3)
    timeout_seconds: float | None = Field(default=None, gt=0, le=120)


class IncidentAnalyze(BaseModel):
    title: str = Field(default="Incident data", min_length=1, max_length=160)
    logs: str = Field(min_length=1, max_length=100_000)
    session_id: str | None = None
    enrich_with_llm: bool = False


class IncidentApproval(BaseModel):
    approved: bool
    comment: str = Field(default="", max_length=1_000)


class DocumentCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=200_000)
    source: str = Field(default="saisie utilisateur", max_length=300)


class RagSearch(BaseModel):
    query: str = Field(min_length=1, max_length=2_000)
    limit: int = Field(default=5, ge=1, le=20)


class RagAnswer(RagSearch):
    use_llm: bool = False


class ToolInvoke(BaseModel):
    arguments: dict[str, Any] = Field(default_factory=dict)
    approved: bool = False
    session_id: str | None = None


class IncidentWorkflowCreate(BaseModel):
    title: str = Field(default="Incident data", min_length=1, max_length=160)
    logs: str = Field(min_length=1, max_length=100_000)
    session_id: str | None = None
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=200)


class RegisterRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=8, max_length=200)
    organization_name: str = Field(default="Mon organisation", min_length=1, max_length=200)


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=200)


class UserCreate(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=8, max_length=200)
    role: Literal["admin", "user"] = "user"


class WorkflowApproval(BaseModel):
    approved: bool
    comment: str = Field(default="", max_length=1_000)
