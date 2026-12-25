from __future__ import annotations

import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


@pytest.fixture
def quota_client():
    app = create_app(Settings(llm_provider="local", worker_count=1, quota_max_queued_per_org=1))
    with TestClient(app) as client:
        yield client


def test_task_submission_returns_429_when_org_queue_is_full(quota_client: TestClient) -> None:
    # La première tâche occupe l'unique worker pendant ~10 s.
    first = quota_client.post(
        "/api/tasks",
        json={"type": "demo_long", "payload": {"duration_seconds": 10}, "timeout_seconds": 20},
    )
    assert first.status_code == 202, first.text
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        if quota_client.get(f"/api/tasks/{first.json()['id']}").json()["status"] == "running":
            break
        time.sleep(0.05)
    # La deuxième remplit le quota d'attente (1), la troisième est rejetée.
    second = quota_client.post("/api/tasks", json={"type": "demo_long", "payload": {"duration_seconds": 0.2}})
    assert second.status_code == 202, second.text
    third = quota_client.post("/api/tasks", json={"type": "demo_long", "payload": {"duration_seconds": 0.2}})
    assert third.status_code == 429, third.text
    assert "Quota" in third.json()["detail"]
    assert third.headers.get("retry-after") == "5"
    quota_client.post(f"/api/tasks/{first.json()['id']}/cancel")
    quota_client.post(f"/api/tasks/{second.json()['id']}/cancel")


def _auth_settings(tmp_path: Path) -> Settings:
    return Settings(
        llm_provider="local",
        worker_count=1,
        database_url=f"sqlite:///{tmp_path}/scaling.db",
        auth_required=True,
        jwt_secret="secret-de-test-fictif",
    )


def _register(client: TestClient, email: str, organization: str) -> dict[str, str]:
    response = client.post(
        "/api/auth/register",
        json={"email": email, "password": "mot-de-passe-solide", "organization_name": organization},
    )
    assert response.status_code == 201, response.text
    return {"Authorization": f"Bearer {response.json()['token']}"}


def test_rag_search_is_filtered_by_organization(tmp_path: Path) -> None:
    app = create_app(_auth_settings(tmp_path))
    with TestClient(app) as client:
        headers_a = _register(client, "a@example.com", "Org A")
        headers_b = _register(client, "b@example.com", "Org B")
        created = client.post(
            "/api/documents",
            json={
                "title": "Procédure de déploiement",
                "content": "La procédure de déploiement Kubernetes interne utilise Argo CD et des manifests signés.",
                "source": "wiki A",
            },
            headers=headers_a,
        )
        assert created.status_code == 201, created.text
        found_a = client.post("/api/rag/search", json={"query": "procédure déploiement Kubernetes"}, headers=headers_a)
        assert found_a.status_code == 200
        assert any("Procédure de déploiement" in result["title"] for result in found_a.json()["results"])
        # Même question depuis l'organisation B : le fragment de A est invisible.
        found_b = client.post("/api/rag/search", json={"query": "procédure déploiement Kubernetes"}, headers=headers_b)
        assert found_b.status_code == 200
        assert all("Procédure de déploiement" not in result["title"] for result in found_b.json()["results"])


def test_health_reports_queue_backend(quota_client: TestClient) -> None:
    health = quota_client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["version"] == "0.8.0"
    assert health.json()["queue"] == "memory"
    assert health.json()["voice"] == {"asr": "stub", "tts": "stub", "transport": "websocket"}
    observability = quota_client.get("/api/observability")
    assert observability.status_code == 200
    quotas = observability.json()["runtime"]["quotas"]
    assert quotas["max_queued_per_org"] == 1
    assert quotas["queue_backend"] == "memory"
