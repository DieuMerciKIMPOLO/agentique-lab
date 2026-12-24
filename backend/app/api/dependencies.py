from typing import Annotated, Any

from fastapi import Depends, HTTPException, Request, WebSocket

from ..auth import LOCAL_USER, AuthError, TokenError
from ..state import Container
from ..store import current_tenant


def get_container(request: Request) -> Container:
    return request.app.state.container


def get_ws_container(websocket: WebSocket) -> Container:
    return websocket.app.state.container


ContainerDep = Annotated[Container, Depends(get_container)]


async def get_current_user(request: Request) -> dict[str, Any]:
    """Résout l'utilisateur courant et positionne le tenant de la requête.

    Dépendance asynchrone : elle s'exécute dans la même tâche que
    l'endpoint, donc le ContextVar du tenant est bien visible par les
    services appelés ensuite (store, orchestrateur, incidents).

    - `AUTH_REQUIRED=false` (défaut local) : utilisateur local historique,
      aucune friction pour la démonstration et les tests existants.
    - `AUTH_REQUIRED=true` : en-tête `Authorization: Bearer <jwt>` exigé,
      utilisateur chargé depuis la base (rôle et organisation à jour).
    """
    container: Container = request.app.state.container
    if not container.settings.auth_required:
        user = dict(LOCAL_USER)
        current_tenant.set({"organization_id": user["organization_id"], "user_id": user["id"]})
        return user
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Authentification requise")
    if container.auth is None:
        raise HTTPException(status_code=503, detail="Authentification non configurée")
    try:
        user = container.auth.authenticate(header[7:].strip())
    except (AuthError, TokenError) as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    current_tenant.set({"organization_id": user["organization_id"], "user_id": user["id"]})
    return user


CurrentUser = Annotated[dict[str, Any], Depends(get_current_user)]


async def require_admin(user: CurrentUser) -> dict[str, Any]:
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Rôle administrateur requis")
    return user


AdminUser = Annotated[dict[str, Any], Depends(require_admin)]


def visible(record: dict[str, Any], user: dict[str, Any]) -> bool:
    """Isolation multi-tenant : un enregistrement sans organisation (données
    de démonstration initiales) reste visible ; sinon, même organisation."""
    organization_id = record.get("organization_id")
    return organization_id is None or organization_id == user["organization_id"]
