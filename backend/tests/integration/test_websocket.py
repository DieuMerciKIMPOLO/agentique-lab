from fastapi.testclient import TestClient


def receive_until(websocket, expected: set[str], limit: int = 40) -> set[str]:
    seen: set[str] = set()
    for _ in range(limit):
        message = websocket.receive_json()
        seen.add(message["event"]["type"] if message["type"] == "event" else message["type"])
        if expected <= seen:
            return seen
    raise AssertionError(f"Messages attendus {expected}, reçus {seen}")


def test_websocket_ping_and_unknown_message(client: TestClient, session_id: str) -> None:
    with client.websocket_connect(f"/ws/sessions/{session_id}") as websocket:
        assert websocket.receive_json()["type"] == "connected"
        websocket.send_json({"type": "ping"})
        assert websocket.receive_json()["type"] == "pong"
        websocket.send_json({"type": "inconnu"})
        error = websocket.receive_json()
        assert error["type"] == "error"
        assert "inconnu" in error["detail"]


def test_websocket_voice_stream_and_background_task(client: TestClient, session_id: str) -> None:
    with client.websocket_connect(f"/ws/sessions/{session_id}") as websocket:
        assert websocket.receive_json()["type"] == "connected"
        websocket.send_json({"type": "voice_turn", "text": "Recherche dans les documents RAG", "launch_task": True})
        seen = receive_until(
            websocket,
            {
                "voice.transcript_partial",
                "voice.response_segment",
                "voice.response_complete",
                "voice.task_launched",
            },
        )
        assert "voice.response_complete" in seen


def test_websocket_interrupt_is_acknowledged(client: TestClient, session_id: str) -> None:
    with client.websocket_connect(f"/ws/sessions/{session_id}") as websocket:
        assert websocket.receive_json()["type"] == "connected"
        websocket.send_json({"type": "voice_turn", "text": "Explique le harness vocal", "launch_task": False})
        websocket.send_json({"type": "interrupt"})
        assert "voice.interrupted" in receive_until(websocket, {"voice.interrupted"})
