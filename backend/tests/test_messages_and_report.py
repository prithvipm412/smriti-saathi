import io

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_upload_and_list_message():
    file_bytes = b"fake-audio-bytes"
    r = client.post(
        "/api/messages",
        files={"file": ("note.webm", io.BytesIO(file_bytes), "audio/webm")},
        data={"from_name": "Rohan", "duration_s": "12"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["from_name"] == "Rohan"
    assert body["played"] is False
    assert body["duration_s"] == 12

    unplayed = client.get("/api/messages/unplayed").json()
    assert any(m["id"] == body["id"] for m in unplayed)

    audio = client.get(f"/api/messages/{body['id']}/audio")
    assert audio.status_code == 200
    assert audio.content == file_bytes

    played = client.post(f"/api/messages/{body['id']}/played").json()
    assert played["played"] is True

    unplayed_after = client.get("/api/messages/unplayed").json()
    assert all(m["id"] != body["id"] for m in unplayed_after)


def test_report_shape_and_disclaimer():
    r = client.get("/api/report")
    assert r.status_code == 200
    body = r.json()
    assert "range" in body and "from" in body["range"] and "to" in body["range"]
    assert body["elder"] is not None
    assert isinstance(body["days"], list)
    assert isinstance(body["alerts"], list)
    assert body["disclaimer"] == "This summary supports a conversation with a doctor. It is not a diagnosis."
    forbidden = ["dementia", "cognitive score", "decline stage", "alzheimer"]
    summary_lower = body["summary_en"].lower()
    assert not any(word in summary_lower for word in forbidden)
