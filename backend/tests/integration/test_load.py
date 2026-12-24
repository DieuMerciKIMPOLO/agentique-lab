"""Test de charge reproductible, intégré à la suite d'intégration.

Soumet 40 tâches courtes à 4 workers et vérifie que toutes se terminent,
avec mesure du débit et des latences. Les seuils sont volontairement
larges (le but est de détecter une régression franche, pas de bencher
la machine de CI). Pour une mesure contre un serveur réel, utiliser
`scripts/load-test.py` (voir docs/modules/montee-en-charge.md).
"""

from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

TASK_COUNT = 40


@pytest.fixture
def load_client():
    app = create_app(Settings(llm_provider="local", worker_count=4))
    with TestClient(app) as client:
        yield client


def test_load_batch_completes_with_measured_throughput(load_client: TestClient) -> None:
    started = time.perf_counter()
    task_ids: list[str] = []
    submit_latencies: list[float] = []
    for _ in range(TASK_COUNT):
        before = time.perf_counter()
        response = load_client.post(
            "/api/tasks",
            json={"type": "demo_long", "payload": {"duration_seconds": 0.2}, "timeout_seconds": 20},
        )
        submit_latencies.append(time.perf_counter() - before)
        assert response.status_code == 202, response.text
        task_ids.append(response.json()["id"])

    deadline = time.monotonic() + 30
    remaining = set(task_ids)
    while remaining and time.monotonic() < deadline:
        listing = load_client.get("/api/tasks").json()
        remaining = {task["id"] for task in listing if task["status"] not in {"completed", "failed", "cancelled"}}
        if remaining:
            time.sleep(0.05)
    elapsed = time.perf_counter() - started

    listing = {task["id"]: task for task in load_client.get("/api/tasks").json()}
    completed = [task_id for task_id in task_ids if listing[task_id]["status"] == "completed"]
    assert len(completed) == TASK_COUNT, f"{len(completed)}/{TASK_COUNT} tâches terminées"
    throughput = TASK_COUNT / elapsed
    # Seuil plancher très conservateur : détecte un effondrement, pas une
    # machine lente. La cible documentée (4 workers) est très supérieure.
    assert throughput > 1.0, f"débit anormalement bas: {throughput:.2f} tâches/s"
    assert max(submit_latencies) < 5.0
