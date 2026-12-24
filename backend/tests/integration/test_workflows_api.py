from fastapi.testclient import TestClient


def test_incident_workflow_api_local_approval_flow(client: TestClient, session_id: str) -> None:
    status = client.get("/api/workflows/status")
    assert status.status_code == 200
    assert status.json()["active_provider"] == "local"
    assert status.json()["real_mistral_verified"] is False

    created = client.post(
        "/api/workflows/incidents",
        json={
            "title": "PySpark OOM",
            "logs": "Lost executor 2\njava.lang.OutOfMemoryError: Java heap space",
            "session_id": session_id,
            "idempotency_key": "api-incident-1",
        },
    )
    assert created.status_code == 202
    execution = created.json()
    assert execution["provider"] == "local"
    assert execution["status"] == "awaiting_approval"
    assert execution["incident"]["proposed_fix"]
    assert execution["external_action_applied"] is False

    duplicate = client.post(
        "/api/workflows/incidents",
        json={
            "title": "PySpark OOM",
            "logs": "Lost executor 2\njava.lang.OutOfMemoryError: Java heap space",
            "session_id": session_id,
            "idempotency_key": "api-incident-1",
        },
    )
    assert duplicate.json()["execution_id"] == execution["execution_id"]

    fetched = client.get(f"/api/workflows/incidents/{execution['execution_id']}")
    assert fetched.status_code == 200
    assert fetched.json()["correlation_id"] == execution["correlation_id"]

    approved = client.post(
        f"/api/workflows/incidents/{execution['execution_id']}/approval",
        json={"approved": True, "comment": "Correctif validé, aucune action externe"},
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "completed"
    assert approved.json()["result"]["external_action_applied"] is False


def test_incident_workflow_api_cancel_and_unknown(client: TestClient) -> None:
    created = client.post(
        "/api/workflows/incidents",
        json={"title": "OOM", "logs": "java.lang.OutOfMemoryError"},
    ).json()
    cancelled = client.post(f"/api/workflows/incidents/{created['execution_id']}/cancel")
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"
    assert client.get("/api/workflows/incidents/workflow_absent").status_code == 404
