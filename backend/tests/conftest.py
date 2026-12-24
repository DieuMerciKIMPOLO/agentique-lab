from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Classe automatiquement les tests selon leur dossier."""
    for item in items:
        parts = Path(str(item.fspath)).parts
        if "unit" in parts:
            item.add_marker(pytest.mark.unit)
        elif "integration" in parts:
            item.add_marker(pytest.mark.integration)


@pytest.fixture
def client() -> Iterator[TestClient]:
    """Application isolée, en mode local, pour chaque test d'intégration."""
    app = create_app(Settings(llm_provider="local", worker_count=1))
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def session_id(client: TestClient) -> str:
    response = client.post("/api/sessions", json={"title": "Session de test"})
    assert response.status_code == 201
    return response.json()["id"]
