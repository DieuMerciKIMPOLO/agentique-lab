from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def make_settings(tmp_path: Path, **overrides) -> Settings:
    values = {
        "llm_provider": "local",
        "worker_count": 1,
        "database_url": f"sqlite:///{tmp_path}/lab.db",
        "auth_required": True,
        "jwt_secret": "secret-de-test-fictif",
    }
    values.update(overrides)
    return Settings(**values)


@pytest.fixture
def auth_client(tmp_path: Path):
    app = create_app(make_settings(tmp_path))
    with TestClient(app) as client:
        yield client


def register(client: TestClient, email: str, organization: str) -> dict:
    response = client.post(
        "/api/auth/register",
        json={"email": email, "password": "mot-de-passe-solide", "organization_name": organization},
    )
    assert response.status_code == 201, response.text
    return response.json()


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_auth_config_and_protection(auth_client: TestClient) -> None:
    config = auth_client.get("/api/auth/config")
    assert config.status_code == 200
    assert config.json()["auth_required"] is True
    assert config.json()["persistence"] is True
    assert auth_client.get("/api/sessions").status_code == 401
    assert auth_client.get("/api/tasks").status_code == 401
    assert auth_client.get("/api/health").status_code == 200


def test_register_login_me_and_bad_credentials(auth_client: TestClient) -> None:
    created = register(auth_client, "admin@example.com", "Org Test")
    me = auth_client.get("/api/auth/me", headers=auth_headers(created["token"]))
    assert me.status_code == 200
    assert me.json()["role"] == "admin"
    bad = auth_client.post("/api/auth/login", json={"email": "admin@example.com", "password": "mauvais"})
    assert bad.status_code == 401
    good = auth_client.post("/api/auth/login", json={"email": "admin@example.com", "password": "mot-de-passe-solide"})
    assert good.status_code == 200
    forged = auth_client.get("/api/auth/me", headers=auth_headers(good.json()["token"] + "x"))
    assert forged.status_code == 401


def test_admin_creates_user_and_roles_enforced(auth_client: TestClient) -> None:
    admin = register(auth_client, "admin@example.com", "Org Test")
    created = auth_client.post(
        "/api/auth/users",
        headers=auth_headers(admin["token"]),
        json={"email": "membre@example.com", "password": "mot-de-passe-solide", "role": "user"},
    )
    assert created.status_code == 201
    member_login = auth_client.post(
        "/api/auth/login", json={"email": "membre@example.com", "password": "mot-de-passe-solide"}
    )
    member_token = member_login.json()["token"]
    forbidden = auth_client.post(
        "/api/auth/users",
        headers=auth_headers(member_token),
        json={"email": "autre@example.com", "password": "mot-de-passe-solide", "role": "user"},
    )
    assert forbidden.status_code == 403
    users = auth_client.get("/api/auth/users", headers=auth_headers(admin["token"]))
    assert {user["email"] for user in users.json()} == {"admin@example.com", "membre@example.com"}


def test_tenant_isolation_between_organizations(auth_client: TestClient) -> None:
    org_a = register(auth_client, "a@example.com", "Org A")
    org_b = register(auth_client, "b@example.com", "Org B")
    session_a = auth_client.post("/api/sessions", headers=auth_headers(org_a["token"]), json={"title": "Session A"})
    assert session_a.status_code == 201
    sessions_b = auth_client.get("/api/sessions", headers=auth_headers(org_b["token"]))
    assert sessions_b.json() == []
    sessions_a = auth_client.get("/api/sessions", headers=auth_headers(org_a["token"]))
    assert [item["title"] for item in sessions_a.json()] == ["Session A"]
    incident = auth_client.post(
        "/api/incidents/analyze",
        headers=auth_headers(org_a["token"]),
        json={"title": "OOM", "logs": "OutOfMemoryError: Java heap space"},
    )
    assert incident.status_code == 201
    assert auth_client.get("/api/incidents", headers=auth_headers(org_b["token"])).json() == []
    assert len(auth_client.get("/api/incidents", headers=auth_headers(org_a["token"])).json()) == 1


def test_persistence_survives_restart(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    app = create_app(settings)
    with TestClient(app) as client:
        created = register(client, "admin@example.com", "Org Persistante")
        headers = auth_headers(created["token"])
        session = client.post("/api/sessions", headers=headers, json={"title": "À retrouver"})
        assert session.status_code == 201
        document = client.post(
            "/api/documents",
            headers=headers,
            json={"title": "Runbook", "content": "Procédure de reprise après incident.", "source": "test"},
        )
        assert document.status_code == 201
    # Nouveau processus simulé : nouvelle application sur la même base.
    app2 = create_app(settings)
    with TestClient(app2) as client2:
        login = client2.post("/api/auth/login", json={"email": "admin@example.com", "password": "mot-de-passe-solide"})
        assert login.status_code == 200
        headers2 = auth_headers(login.json()["token"])
        titles = [item["title"] for item in client2.get("/api/sessions", headers=headers2).json()]
        assert "À retrouver" in titles
        documents = client2.get("/api/documents", headers=headers2).json()
        assert any(item["title"] == "Runbook" for item in documents)
        audit_actions = [item["action"] for item in client2.get("/api/audit", headers=headers2).json()]
        assert "session.created" in audit_actions


def test_local_mode_without_auth_still_works(tmp_path: Path) -> None:
    app = create_app(make_settings(tmp_path, auth_required=False))
    with TestClient(app) as client:
        assert client.get("/api/sessions").status_code == 200
        me = client.get("/api/auth/me")
        assert me.status_code == 200
        assert me.json()["organization_id"] == "local"
