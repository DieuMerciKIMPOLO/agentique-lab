"""Authentification multi-utilisateur (v0.4.0).

- Mots de passe : PBKDF2-HMAC-SHA256 salé (bibliothèque standard), jamais
  stockés en clair, format `pbkdf2_sha256$iterations$sel$empreinte`.
- Sessions : JWT HS256 signé avec `JWT_SECRET`, échéance configurable.
  L'implémentation est volontairement explicite et testée plutôt que
  dépendante d'une bibliothèque externe.
- Rôles : `admin` (gère les utilisateurs de son organisation) et `user`.
- Isolation : chaque utilisateur appartient à une organisation (tenant) ;
  les lectures métier sont filtrées par organisation dans le repository.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import Any

from .repository import Repository

PBKDF2_ITERATIONS = 240_000
ROLES = ("admin", "user")

LOCAL_USER: dict[str, Any] = {
    "id": "user_local",
    "organization_id": "local",
    "email": "local@agentique-lab.dev",
    "role": "admin",
    "is_active": True,
}


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, iterations, salt_b64, digest_b64 = stored.split("$")
        if scheme != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), base64.b64decode(salt_b64), int(iterations))
        return hmac.compare_digest(base64.b64encode(digest).decode(), digest_b64)
    except (ValueError, TypeError):
        return False


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _b64url_decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


class TokenError(ValueError):
    pass


def create_token(user: dict[str, Any], secret: str, expire_minutes: int = 720) -> str:
    now = int(time.time())
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "sub": user["id"],
        "org": user["organization_id"],
        "email": user["email"],
        "role": user["role"],
        "iat": now,
        "exp": now + expire_minutes * 60,
    }
    signing_input = f"{_b64url(json.dumps(header).encode())}.{_b64url(json.dumps(payload).encode())}"
    signature = hmac.new(secret.encode(), signing_input.encode(), hashlib.sha256).digest()
    return f"{signing_input}.{_b64url(signature)}"


def decode_token(token: str, secret: str) -> dict[str, Any]:
    parts = token.split(".")
    if len(parts) != 3:
        raise TokenError("Jeton mal formé")
    signing_input = f"{parts[0]}.{parts[1]}"
    expected = hmac.new(secret.encode(), signing_input.encode(), hashlib.sha256).digest()
    try:
        provided = _b64url_decode(parts[2])
        payload = json.loads(_b64url_decode(parts[1]))
    except (ValueError, TypeError) as exc:
        raise TokenError("Jeton illisible") from exc
    if not hmac.compare_digest(expected, provided):
        raise TokenError("Signature invalide")
    if int(payload.get("exp", 0)) < int(time.time()):
        raise TokenError("Jeton expiré")
    return payload


class AuthError(ValueError):
    pass


class AuthService:
    def __init__(self, repository: Repository | None, jwt_secret: str, jwt_expire_minutes: int = 720) -> None:
        self.repository = repository
        self.jwt_secret = jwt_secret
        self.jwt_expire_minutes = jwt_expire_minutes

    @property
    def enabled(self) -> bool:
        return self.repository is not None

    def register(self, email: str, password: str, organization_name: str) -> dict[str, Any]:
        """Crée une organisation et son premier utilisateur (rôle admin)."""
        repo = self._require_repo()
        if len(password) < 8:
            raise AuthError("Mot de passe trop court (8 caractères minimum)")
        if repo.get_user_by_email(email) is not None:
            raise AuthError("Un compte existe déjà avec cet e-mail")
        organization = repo.create_organization(organization_name)
        user = repo.create_user(organization["id"], email, hash_password(password), role="admin")
        return {"user": user, "organization": organization, "token": self._token(user)}

    def create_user(self, actor: dict[str, Any], email: str, password: str, role: str = "user") -> dict[str, Any]:
        repo = self._require_repo()
        if actor.get("role") != "admin":
            raise AuthError("Seul un administrateur peut créer un utilisateur")
        if role not in ROLES:
            raise AuthError(f"Rôle inconnu: {role}")
        if len(password) < 8:
            raise AuthError("Mot de passe trop court (8 caractères minimum)")
        if repo.get_user_by_email(email) is not None:
            raise AuthError("Un compte existe déjà avec cet e-mail")
        return repo.create_user(actor["organization_id"], email, hash_password(password), role=role)

    def login(self, email: str, password: str) -> dict[str, Any]:
        repo = self._require_repo()
        user = repo.get_user_by_email(email)
        if user is None or not user.get("is_active", True) or not verify_password(password, user["password_hash"]):
            raise AuthError("Identifiants invalides")
        public = {key: value for key, value in user.items() if key != "password_hash"}
        return {"user": public, "token": self._token(public)}

    def authenticate(self, token: str) -> dict[str, Any]:
        repo = self._require_repo()
        payload = decode_token(token, self.jwt_secret)
        user = repo.get_user(str(payload.get("sub", "")))
        if user is None or not user.get("is_active", True):
            raise AuthError("Utilisateur introuvable ou inactif")
        return user

    def _token(self, user: dict[str, Any]) -> str:
        return create_token(user, self.jwt_secret, self.jwt_expire_minutes)

    def _require_repo(self) -> Repository:
        if self.repository is None:
            raise AuthError("Authentification indisponible sans persistance (DATABASE_URL non configurée)")
        return self.repository
