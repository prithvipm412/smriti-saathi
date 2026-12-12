"""POST /api/distress threads `source` through to the alert text
(frontend/android/BUGS_FOR_MAC_A.md #4): a fall-detected alert must not say
"(distress button pressed)"."""
import pytest
from fastapi.testclient import TestClient

from app.db import SessionLocal
from app.main import app
from app.models import Alert, Elder
from app.seed import seed

client = TestClient(app)


@pytest.fixture(autouse=True)
def fresh():
    with SessionLocal() as session:
        seed(session)
    yield


def _address() -> str:
    with SessionLocal() as session:
        return session.query(Elder).first().address_term


def _post(source, transcript=None) -> dict:
    r = client.post("/api/distress", json={"transcript": transcript, "uttered_at": None, "source": source})
    assert r.status_code == 200, r.text
    alerts = client.get("/api/alerts").json()
    return next(a for a in alerts if a["id"] == r.json()["alert_id"])


def test_fall_without_answer_gets_its_own_english_and_hindi_text():
    a = _post("fall")
    m = _address()
    assert a["reason"] == f"{m} may have fallen and did not respond."
    assert a["reason_hi"] == f"{m} shayad gir gaye aur jawab nahi diya."
    assert "button" not in a["reason"] and "button" not in a["reason_hi"]
    assert a["kind"] == "distress" and a["severity"] == "critical"
    assert a["distress_source"] == "fall"


def test_fall_with_a_distress_phrase_quotes_it():
    a = _post("fall", "main gir gayi")
    m = _address()
    assert a["reason"] == f'{m} may have fallen: said "main gir gayi".'
    assert a["reason_hi"] == f'{m} shayad gir gaye: "main gir gayi" kaha.'
    assert a["distress_source"] == "fall"


def test_button_and_voice_wording_unchanged_for_existing_callers():
    m = _address()
    button = _post("button")
    assert button["reason"] == f"{m} may need help (distress button pressed)."
    assert button["reason_hi"] == f"{m} ko madad ki zarurat ho sakti hai (button dabaya gaya)."
    assert button["distress_source"] == "button"

    voice = _post("voice", "bachao")
    assert voice["reason"] == f'{m} may need help: said "bachao".'
    assert voice["reason_hi"] == f'{m} ko madad ki zarurat ho sakti hai: "bachao" kaha.'
    assert voice["distress_source"] == "voice"

    # Voice without a transcript no longer wrongly claims a button press.
    silent = _post("voice")
    assert "button" not in silent["reason"] and "button" not in silent["reason_hi"]


def test_unknown_source_still_raises_the_alert_with_generic_wording():
    a = _post("smartwatch")
    m = _address()
    assert a["reason"] == f"{m} may need help."
    assert a["reason_hi"] == f"{m} ko madad ki zarurat ho sakti hai."
    assert a["distress_source"] == "other"
    assert a["severity"] == "critical"


def test_source_is_case_insensitive():
    assert _post("FALL")["distress_source"] == "fall"


def test_fall_alert_reaches_the_sse_alert_event_with_its_source(monkeypatch):
    from app.events import bus
    monkeypatch.setattr(bus, "loop", None)
    q = bus.subscribe("family")
    try:
        _post("fall")
        events = []
        while not q.empty():
            events.append(q.get_nowait())
        alert_events = [e["data"] for e in events if e["event"] == "alert"]
        assert alert_events and alert_events[-1]["distress_source"] == "fall"
        assert alert_events[-1]["reason"].endswith("may have fallen and did not respond.")
    finally:
        bus.unsubscribe("family", q)


def test_interpret_detected_distress_is_tagged_voice():
    r = client.post("/api/interpret", json={
        "alternatives": [{"text": "main gir gayi, bachao", "confidence": 0.9}],
        "expected": "free",
        "context": {"prompt": "checkin_help", "ref_id": None},
    })
    assert r.status_code == 200, r.text
    assert r.json()["intent"] == "distress"
    with SessionLocal() as session:
        latest = session.query(Alert).filter(Alert.kind == "distress").order_by(Alert.id.desc()).first()
        assert latest.distress_source == "voice"
        assert "button" not in latest.reason


def test_non_distress_alerts_have_null_distress_source():
    alerts = client.get("/api/alerts").json()
    for a in alerts:
        if a["kind"] != "distress":
            assert a["distress_source"] is None
