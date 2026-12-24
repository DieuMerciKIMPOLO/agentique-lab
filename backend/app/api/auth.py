from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from ..auth import AuthError
from ..models import LoginRequest, RegisterRequest, UserCreate
from .dependencies import AdminUser, ContainerDep, CurrentUser

router = APIRouter(prefix="/api/auth", tags=["authentification"])


@router.get("/config")
async def auth_config(container: ContainerDep) -> dict[str, Any]:
    """Configuration publique consommée par le frontend (écran de connexion)."""
    return {
        "auth_required": container.settings.auth_required,
        "persistence": container.repository is not None,
        "cache": container.cache.name,
    }


@router.post("/register", status_code=201)
async def register(payload: RegisterRequest, container: ContainerDep) -> dict[str, Any]:
    if container.auth is None:
        raise HTTPException(status_code=503, detail="Persistance non configurée (DATABASE_URL)")
    try:
        result = container.auth.register(payload.email, payload.password, payload.organization_name)
    except AuthError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    container.store.audit_log("auth.registered", {"email": payload.email})
    return result


@router.post("/login")
async def login(payload: LoginRequest, container: ContainerDep) -> dict[str, Any]:
    if container.auth is None:
        raise HTTPException(status_code=503, detail="Persistance non configurée (DATABASE_URL)")
    try:
        result = container.auth.login(payload.email, payload.password)
    except AuthError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    container.store.audit_log("auth.login", {"email": payload.email})
    return result


@router.get("/me")
async def me(user: CurrentUser) -> dict[str, Any]:
    return user


@router.post("/users", status_code=201)
async def create_user(payload: UserCreate, user: AdminUser, container: ContainerDep) -> dict[str, Any]:
    if container.auth is None:
        raise HTTPException(status_code=503, detail="Persistance non configurée (DATABASE_URL)")
    try:
        created = container.auth.create_user(user, payload.email, payload.password, payload.role)
    except AuthError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    container.store.audit_log("auth.user_created", {"email": payload.email, "role": payload.role})
    return created


@router.get("/users")
async def list_users(user: AdminUser, container: ContainerDep) -> list[dict[str, Any]]:
    if container.repository is None:
        return []
    return container.repository.list_users(user["organization_id"])
