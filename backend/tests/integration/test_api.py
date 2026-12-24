import time

from fastapi.testclient import TestClient


def wait_for_task_status(client: TestClient, task_id: str, status: str) -> dict:
    deadline = time.time() + 3
    current: dict = {}
    while time.time() < deadline:
        current = client.get(f"/api/tasks/{task_id}").json()
        if current["status"] == status:
            return current
        time.sleep(0.02)
    raise AssertionError(f"Statut {status} non atteint: {current}")


def test_health_session_events_and_audit(client: TestClient, session_id: str) -> None:
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert health.json()["llm"]["active_provider"] == "local"

    sessions = client.get("/api/sessions")
    assert any(session["id"] == session_id for session in sessions.json())
    events = client.get("/api/events", params={"session_id": session_id})
    assert events.status_code == 200
    assert client.get("/api/audit").status_code == 200


def test_incident_analysis_and_human_approval(client: TestClient, session_id: str) -> None:
    incident = client.post(
        "/api/incidents/analyze",
        json={
            "title": "OOM",
            "logs": "Lost executor 2\njava.lang.OutOfMemoryError: Java heap space",
            "session_id": session_id,
        },
    )
    assert incident.status_code == 201
    incident_id = incident.json()["id"]
    assert incident.json()["status"] == "awaiting_approval"

    approved = client.post(f"/api/incidents/{incident_id}/approval", json={"approved": True, "comment": "OK"})
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"


def test_document_ingestion_rag_search_and_answer(client: TestClient) -> None:
    created = client.post(
        "/api/documents",
        json={
            "title": "Guide de test",
            "content": "Les workers asynchrones publient leurs résultats comme événements corrélés.",
            "source": "test d'intégration",
        },
    )
    assert created.status_code == 201

    search = client.post("/api/rag/search", json={"query": "workers événements corrélés", "limit": 3})
    assert search.status_code == 200
    assert search.json()["results"]

    answer = client.post("/api/rag/answer", json={"query": "Comment les workers publient-ils ?", "limit": 3})
    assert answer.status_code == 200
    assert answer.json()["citations"]
    assert answer.json()["provider"] == "local"


def test_sensitive_tool_requires_approval_through_api(client: TestClient, session_id: str) -> None:
    incident = client.post(
        "/api/incidents/analyze",
        json={"title": "OOM", "logs": "java.lang.OutOfMemoryError", "session_id": session_id},
    ).json()

    forbidden = client.post(
        "/api/tools/incident.approve_fix/invoke",
        json={"arguments": {"incident_id": incident["id"]}, "approved": False, "session_id": session_id},
    )
    assert forbidden.status_code == 403

    approved = client.post(
        "/api/tools/incident.approve_fix/invoke",
        json={"arguments": {"incident_id": incident["id"]}, "approved": True, "session_id": session_id},
    )
    assert approved.status_code == 200
    assert approved.json()["result"]["status"] == "approved"


def test_task_lifecycle_and_cancellation(client: TestClient, session_id: str) -> None:
    task = client.post(
        "/api/tasks",
        json={"type": "demo_long", "session_id": session_id, "payload": {"duration_seconds": 3}},
    )
    assert task.status_code == 202
    task_id = task.json()["id"]
    wait_for_task_status(client, task_id, "running")

    cancelled = client.post(f"/api/tasks/{task_id}/cancel")
    assert cancelled.status_code == 200
    assert wait_for_task_status(client, task_id, "cancelled")["status"] == "cancelled"


def test_api_validation_and_unknown_resources(client: TestClient) -> None:
    assert client.post("/api/rag/search", json={"query": "", "limit": 3}).status_code == 422
    assert client.post("/api/tasks", json={"type": "inconnu"}).status_code == 422
    assert client.get("/api/tasks/task_absente").status_code == 404
    assert client.post("/api/tools/outil.absent/invoke", json={"arguments": {}}).status_code == 404
