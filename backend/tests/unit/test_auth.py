from __future__ import annotations

import pytest

from app.auth import AuthService, create_token, decode_token, hash_password, verify_password
from app.db import build_engine
from app.migrations import applied_migrations, run_migrations
from app.repository import Repository


@pytest.fixture
def repository(tmp_path) -> Repository:
    return Repository(build_engine(f"sqlite:///{tmp_path}/auth.db"))


def test_password_hashing_is_salted_and_verifiable() -> None:
    first = hash_password("mot-de-passe-solide")
    second = hash_password("mot-de-passe-solide")
    assert first != second  # sel aléatoire
    assert "mot-de-passe-solide" not in first
    assert verify_password("mot-de-passe-solide", first)
    assert not verify_password("mauvais-mot-de-passe", first)
    assert not verify_password("x", "format-invalide")


def test_jwt_roundtrip_and_tampering(repository: Repository) -> None:
    service = AuthService(repository, "secret-de-test", 60)
    result = service.register("admin@example.com", "mot-de-passe-solide", "Org Test")
    token = result["token"]
    payload = decode_token(token, "secret-de-test")
    assert payload["email"] == "admin@example.com"
    assert payload["role"] == "admin"
    with pytest.raises(ValueError):
        decode_token(token, "autre-secret")
    with pytest.raises(ValueError):
        decode_token(token + "x", "secret-de-test")
    expired = create_token(result["user"], "secret-de-test", expire_minutes=-1)
    with pytest.raises(ValueError):
        decode_token(expired, "secret-de-test")


def test_register_login_and_failures(repository: Repository) -> None:
    service = AuthService(repository, "secret-de-test", 60)
    created = service.register("admin@example.com", "mot-de-passe-solide", "Org Test")
    assert created["user"]["role"] == "admin"
    assert "password_hash" not in created["user"]
    logged = service.login("admin@example.com", "mot-de-passe-solide")
    assert logged["user"]["email"] == "admin@example.com"
    with pytest.raises(ValueError):
        service.login("admin@example.com", "mauvais-mot-de-passe")
    with pytest.raises(ValueError):
        service.login("inconnu@example.com", "mot-de-passe-solide")
    with pytest.raises(ValueError):
        service.register("admin@example.com", "mot-de-passe-solide", "Autre Org")
    with pytest.raises(ValueError):
        service.register("court@example.com", "court", "Org")


def test_roles_and_tenant_isolation(repository: Repository) -> None:
    service = AuthService(repository, "secret-de-test", 60)
    org_a = service.register("a@example.com", "mot-de-passe-solide", "Org A")
    org_b = service.register("b@example.com", "mot-de-passe-solide", "Org B")
    member = service.create_user(org_a["user"], "membre@example.com", "mot-de-passe-solide", role="user")
    assert member["organization_id"] == org_a["user"]["organization_id"]
    with pytest.raises(ValueError):
        service.create_user(member, "interdit@example.com", "mot-de-passe-solide")
    users_a = repository.list_users(org_a["user"]["organization_id"])
    users_b = repository.list_users(org_b["user"]["organization_id"])
    assert {user["email"] for user in users_a} == {"a@example.com", "membre@example.com"}
    assert {user["email"] for user in users_b} == {"b@example.com"}


def test_migrations_are_versioned_and_idempotent(tmp_path) -> None:
    engine = build_engine(f"sqlite:///{tmp_path}/migrations.db")
    assert run_migrations(engine) == ["0001_initial"]
    assert run_migrations(engine) == []
    assert applied_migrations(engine) == ["0001_initial"]
