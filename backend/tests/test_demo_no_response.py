from fastapi.testclient import TestClient

from app.main import app
from app.events import bus

client = TestClient(app)


def test_no_response_trigger_publishes_sse_event_and_resets_flag():
    queue = bus.subscribe("elder")
    try:
        r = client.post("/api/demo/trigger/no_response")
        assert r.status_code == 200
        assert r.json() == {"ok": True}

        assert not queue.empty()
        payload = queue.get_nowait()
        assert payload["event"] == "simulate_no_response"
        assert payload["data"] == {}

        state = client.get("/api/demo/state").json()
        assert state["simulate_no_response"] is False
    finally:
        bus.unsubscribe("elder", queue)
