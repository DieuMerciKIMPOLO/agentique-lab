"""WebSocket vocale durcie (v0.6.0) : jeton JWT exigé quand AUTH_REQUIRED
est actif, tour audio transcrit côté serveur, synthèse TTS en retour."""

from __future__ import annotations

import base64
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.config import Settings
from app.main import create_app


@pytest.fixture
def auth_ws_client(tmp_path: Path):
    settings = Settings(
        llm_provider="local",
        worker_count=1,
        database_url=f"sqlite:///{tmp_path}/ws-auth.db",
        auth_required=True,
        jwt_secret="secret-de-test-fictif",
    )
    app = create_app(settings)
    with TestClient(app) as client:
        yield client


def _register(client: TestClient) -> str:
    response = client.post(
        "/api/auth/register",
        json={"email": "vocal@example.com", "password": "mot-de-passe-solide", "organization_name": "Org Vocale"},
    )
    assert response.status_code == 201, response.text
    return response.json()["token"]


def test_websocket_rejected_without_token(auth_ws_client: TestClient) -> None:
    with pytest.raises(WebSocketDisconnect) as excinfo:
        with auth_ws_client.websocket_connect("/ws/sessions/session_quelconque") as websocket:
            websocket.receive_json()
    assert excinfo.value.code == 4401


def test_websocket_rejected_with_invalid_token(auth_ws_client: TestClient) -> None:
    with pytest.raises(WebSocketDisconnect) as excinfo:
        with auth_ws_client.websocket_connect("/ws/sessions/s?token=jeton-invalide") as websocket:
            websocket.receive_json()
    assert excinfo.value.code == 4401


def test_websocket_accepted_with_valid_token(auth_ws_client: TestClient) -> None:
    token = _register(auth_ws_client)
    session = auth_ws_client.post(
        "/api/sessions", json={"title": "Session vocale"}, headers={"Authorization": f"Bearer {token}"}
    )
    assert session.status_code == 201, session.text
    session_id = session.json()["id"]
    with auth_ws_client.websocket_connect(f"/ws/sessions/{session_id}?token={token}") as websocket:
        connected = websocket.receive_json()
        assert connected["type"] == "connected"
        assert connected["voice"] == {"asr": "stub", "tts": "stub", "transport": "websocket"}
        websocket.send_json({"type": "ping"})
        assert websocket.receive_json()["type"] == "pong"


def test_websocket_audio_turn_uses_server_asr(client: TestClient, session_id: str) -> None:
    audio_b64 = base64.b64encode(b"RIFF-faux-audio").decode()
    with client.websocket_connect(f"/ws/sessions/{session_id}") as websocket:
        assert websocket.receive_json()["type"] == "connected"
        websocket.send_json({"type": "audio_turn", "audio_base64": audio_b64, "media_type": "audio/wav"})
        seen: dict[str, dict] = {}
        for _ in range(40):
            message = websocket.receive_json()
            seen[message["type"]] = message
            if "voice.response_complete" in seen and "voice.audio" in seen:
                break
        assert seen["voice.transcript_final"]["is_stub"] is True
        assert seen["voice.transcript_final"]["provider"] == "stub"
        assert "voice.response_complete" in seen
        audio_message = seen["voice.audio"]
        assert audio_message["media_type"] == "audio/wav"
        assert base64.b64decode(audio_message["audio_base64"])[:4] == b"RIFF"


def test_websocket_audio_turn_rejects_bad_base64(client: TestClient, session_id: str) -> None:
    with client.websocket_connect(f"/ws/sessions/{session_id}") as websocket:
        assert websocket.receive_json()["type"] == "connected"
        websocket.send_json({"type": "audio_turn", "audio_base64": "!!!pas-du-base64!!!"})
        error = websocket.receive_json()
        assert error["type"] == "error"
        assert "base64" in error["detail"]
