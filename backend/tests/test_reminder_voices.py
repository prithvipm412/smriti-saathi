"""Family-recorded reminder voices: upload/replace/delete/list (caregiver),
fetch (device, own elder only), /api/schedule fields, voice_updated SSE,
limits (1 MiB, 15 s, real audio only), backups and cascade deletes.

Audio fixtures are built byte-by-byte below (no ffmpeg in the test image).
The parser was also checked against real ffmpeg output for every format,
including MediaRecorder-style webm with no Duration element."""
import io
import struct
import tarfile
import wave
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.clock import virtual_now
from app.config import BACKUPS_DIR, REMINDER_VOICES_DIR
from app.engine.scheduler import materialize_checkins, materialize_doses
from app.db import SessionLocal
from app.engine.backup import backup_once
from app.events import bus
from app.main import app
from app.models import Caregiver, CaregiverToken, Device, Elder, Medicine, ReminderVoice
from app.seed import DEMO_ELDER_DEVICE_TOKEN, DEMO_FAMILY_DEVICE_TOKEN, seed

client = TestClient(app)

CAREGIVER_TOKEN = "bt_test_reminder_voices"
ELDER = {"Authorization": f"Bearer {DEMO_ELDER_DEVICE_TOKEN}"}
FAMILY = {"Authorization": f"Bearer {DEMO_FAMILY_DEVICE_TOKEN}"}
CG = {"Authorization": f"Bearer {CAREGIVER_TOKEN}"}


# --- audio builders -------------------------------------------------------


def make_wav(seconds: float, rate: int = 8000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(1)
        w.setframerate(rate)
        w.writeframes(b"\x80" * int(seconds * rate))
    return buf.getvalue()


def _ogg_page(header_type: int, granule: int, seq: int, payload: bytes) -> bytes:
    lacing = [255] * (len(payload) // 255) + [len(payload) % 255]
    return (
        b"OggS" + bytes([0, header_type]) + struct.pack("<qIII", granule, 1, seq, 0)
        + bytes([len(lacing)]) + bytes(lacing) + payload
    )


def make_ogg_opus(seconds: float) -> bytes:
    pre_skip = 312
    head = b"OpusHead" + bytes([1, 1]) + struct.pack("<HIhB", pre_skip, 48000, 0, 0)
    return (
        _ogg_page(0x02, 0, 0, head)
        + _ogg_page(0x00, 0, 1, b"OpusTags" + struct.pack("<I", 0) + struct.pack("<I", 0))
        + _ogg_page(0x04, pre_skip + int(seconds * 48000), 2, b"\x00" * 300)
    )


def make_mp3(seconds: float) -> bytes:
    # MPEG1 Layer III, 128 kbps, 44.1 kHz, no padding: 417-byte frames of 1152 samples.
    frame = b"\xff\xfb\x90\x00" + b"\x00" * 413
    frames = round(seconds / (1152 / 44100))
    id3 = b"ID3\x04\x00\x00\x00\x00\x00\x0a" + b"\x00" * 10
    return id3 + frame * frames


def _box(btype: bytes, payload: bytes) -> bytes:
    return struct.pack(">I", 8 + len(payload)) + btype + payload


def make_m4a(seconds: float, handler: bytes = b"soun") -> bytes:
    timescale = 1000
    mvhd = _box(b"mvhd", b"\x00" * 12 + struct.pack(">II", timescale, int(seconds * timescale)) + b"\x00" * 80)
    hdlr = _box(b"hdlr", b"\x00" * 8 + handler + b"\x00" * 12 + b"\x00")
    trak = _box(b"trak", _box(b"mdia", hdlr))
    return (
        _box(b"ftyp", b"M4A " + b"\x00\x00\x00\x00" + b"M4A isom")
        + _box(b"moov", mvhd + trak)
        + _box(b"mdat", b"\x00" * 200)
    )


def _ebml(eid: bytes, payload: bytes, unknown: bool = False) -> bytes:
    size = b"\x01\xff\xff\xff\xff\xff\xff\xff" if unknown else b"\x01" + len(payload).to_bytes(7, "big")
    return eid + size + payload


def make_webm(seconds: float, with_duration: bool, track_type: int = 2) -> bytes:
    """with_duration=False mimics browser MediaRecorder: no Info/Duration,
    unknown-size Segment and Clusters."""
    header = _ebml(b"\x1a\x45\xdf\xa3", _ebml(b"\x42\x82", b"webm"))
    info_children = _ebml(b"\x2a\xd7\xb1", (1_000_000).to_bytes(3, "big"))
    if with_duration:
        info_children += _ebml(b"\x44\x89", struct.pack(">d", seconds * 1000))
    info = _ebml(b"\x15\x49\xa9\x66", info_children)
    tracks = _ebml(b"\x16\x54\xae\x6b", _ebml(b"\xae", _ebml(b"\xd7", b"\x01") + _ebml(b"\x83", bytes([track_type]))))
    clusters = b""
    total_ms = int(seconds * 1000)
    for cluster_start in range(0, total_ms, 1000):
        blocks = b""
        for rel in range(0, min(1000, total_ms - cluster_start + 1), 20):
            blocks += _ebml(b"\xa3", b"\x81" + struct.pack(">h", rel) + b"\x80" + b"\x00" * 10)
        clusters += _ebml(b"\x1f\x43\xb6\x75", _ebml(b"\xe7", cluster_start.to_bytes(4, "big")) + blocks, unknown=True)
    segment = _ebml(b"\x18\x53\x80\x67", info + tracks + clusters, unknown=True)
    return header + segment


# --- fixtures & helpers ---------------------------------------------------


@pytest.fixture(autouse=True)
def fresh_household():
    with SessionLocal() as session:
        seed(session)
        caregiver = session.query(Caregiver).first()
        session.add(CaregiverToken(token=CAREGIVER_TOKEN, caregiver_id=caregiver.id, created_at="2026-12-12T00:00:00+05:30"))
        session.commit()
        # Make sure /api/schedule has upcoming doses and both check-ins.
        now = virtual_now(session)
        materialize_doses(session, now, window_hours=48)
        materialize_checkins(session, now, window_hours=48)
        session.commit()
    client.cookies.clear()
    yield


def elder_id() -> int:
    with SessionLocal() as session:
        return session.query(Elder).order_by(Elder.id).first().id


def medicine_ids() -> list[int]:
    with SessionLocal() as session:
        return [m.id for m in session.query(Medicine).order_by(Medicine.id).all()]


def upload(kind: str, data: bytes, *, eid: int | None = None, medicine_id: int | None = None,
           filename: str = "clip.webm", content_type: str = "audio/webm", headers=CG):
    params = {"medicine_id": medicine_id} if medicine_id is not None else {}
    return client.put(
        f"/api/elders/{eid or elder_id()}/reminder-voices/{kind}",
        params=params,
        files={"audio": (filename, data, content_type)},
        headers=headers,
    )


def add_second_elder() -> tuple[int, str]:
    with SessionLocal() as session:
        other = Elder(name="Other Elder", address_term="Dadi", language="hi-IN", paused=False, consent_given=True)
        session.add(other)
        session.flush()
        session.add(Device(token="dt_other_elder", role="elder", device_name="Other phone",
                           paired_at="2026-12-12T00:00:00+05:30", revoked=False, elder_id=other.id))
        session.commit()
        return other.id, "dt_other_elder"


def stored_files() -> list:
    return sorted(p for p in REMINDER_VOICES_DIR.rglob("*") if p.is_file())


# --- formats & limits -------------------------------------------------------


@pytest.mark.parametrize("name,data,ctype,expected_ms,expected_mime", [
    ("wav", make_wav(5), "audio/wav", 5000, "audio/wav"),
    ("ogg", make_ogg_opus(4), "audio/ogg", 4000, "audio/ogg"),
    ("mp3", make_mp3(6), "audio/mpeg", 6008, "audio/mpeg"),
    ("m4a", make_m4a(7), "audio/mp4", 7000, "audio/mp4"),
    ("webm-declared", make_webm(8, with_duration=True), "audio/webm", 8000, "audio/webm"),
    ("webm-mediarecorder", make_webm(9, with_duration=False), "video/webm", 9000, "audio/webm"),
])
def test_each_supported_format_is_accepted_with_its_real_duration(name, data, ctype, expected_ms, expected_mime):
    r = upload("checkin_morning", data, content_type=ctype)
    assert r.status_code == 201, r.text
    body = r.json()
    assert abs(body["duration_ms"] - expected_ms) <= 30
    assert body["content_type"] == expected_mime
    assert body["size_bytes"] == len(data)


@pytest.mark.parametrize("data", [
    make_wav(16), make_ogg_opus(16), make_mp3(16), make_m4a(16),
    make_webm(16, with_duration=True), make_webm(16, with_duration=False),
], ids=["wav", "ogg", "mp3", "m4a", "webm-declared", "webm-mediarecorder"])
def test_recordings_over_15_seconds_are_rejected(data):
    r = upload("medicine", data)
    assert r.status_code == 422
    assert "15" in r.json()["detail"]
    assert stored_files() == []


def test_exactly_15_seconds_is_accepted():
    assert upload("medicine", make_wav(15)).status_code == 201


def test_files_over_1_mib_are_rejected_with_413():
    big = make_wav(140, rate=8000)  # ~1.1 MB, and short of nothing but size
    assert len(big) > 1024 * 1024
    r = upload("medicine", big, content_type="audio/wav")
    assert r.status_code == 413
    assert stored_files() == []


@pytest.mark.parametrize("data,ctype", [
    (b"<html><script>alert(1)</script></html>", "audio/webm"),  # lies about its type
    (b"\x89PNG\r\n\x1a\n" + b"\x00" * 100, "audio/mpeg"),
    (b"just text pretending to be audio", "audio/wav"),
    (make_m4a(3, handler=b"vide"), "audio/mp4"),  # video track
    (make_webm(3, with_duration=True, track_type=1), "video/webm"),  # video track
    (make_wav(3), "image/png"),  # real audio, but declared as something else entirely
])
def test_non_audio_content_is_rejected_with_415(data, ctype):
    r = upload("medicine", data, content_type=ctype)
    assert r.status_code == 415, r.text
    assert stored_files() == []


def test_unmeasurable_audio_is_rejected_not_waved_through():
    # Fragmented-MP4 style: moov with a 0 duration. Must not count as a 0 s clip.
    r = upload("medicine", make_m4a(0), content_type="audio/mp4")
    assert r.status_code == 422


def test_client_filename_never_reaches_the_filesystem():
    r = upload("medicine", make_wav(2), filename="../../../../etc/passwd.mp3", content_type="audio/mpeg")
    assert r.status_code == 201
    files = stored_files()
    assert len(files) == 1
    assert files[0].parent == REMINDER_VOICES_DIR / f"elder_{elder_id()}"
    assert files[0].suffix == ".wav"  # sniffed, not taken from the filename
    assert "passwd" not in files[0].name


def test_invalid_kind_medicine_and_elder():
    meds = medicine_ids()
    assert upload("lunch", make_wav(2)).status_code == 404
    assert upload("checkin_morning", make_wav(2), medicine_id=meds[0]).status_code == 422
    assert upload("medicine", make_wav(2), medicine_id=999999).status_code == 404
    assert upload("medicine", make_wav(2), eid=999999).status_code == 404


# --- auth -------------------------------------------------------------------


def test_caregiver_endpoints_require_a_caregiver_not_a_device():
    eid = elder_id()
    for headers in ({}, ELDER, FAMILY, {"Authorization": "Bearer bt_not_a_real_token"}):
        assert upload("medicine", make_wav(2), headers=headers).status_code == 401
        assert client.get(f"/api/elders/{eid}/reminder-voices", headers=headers).status_code == 401
        assert client.delete(f"/api/elders/{eid}/reminder-voices/medicine", headers=headers).status_code == 401
    assert stored_files() == []


def test_audio_fetch_requires_auth_and_rejects_revoked_devices():
    voice = upload("medicine", make_wav(2)).json()
    assert client.get(voice["voice_url"]).status_code == 401
    with SessionLocal() as session:
        session.query(Device).filter(Device.token == DEMO_ELDER_DEVICE_TOKEN).update({"revoked": True})
        session.commit()
    assert client.get(voice["voice_url"], headers=ELDER).status_code == 401


def test_elder_device_fetches_its_audio_by_header_or_token_query():
    data = make_wav(2)
    voice = upload("medicine", data).json()

    r = client.get(voice["voice_url"], headers=ELDER)
    assert r.status_code == 200
    assert r.content == data
    assert r.headers["content-type"].startswith("audio/wav")
    assert r.headers["x-content-type-options"] == "nosniff"

    # <audio src> can't set headers, so ?token= works like /api/stream.
    r = client.get(voice["voice_url"] + f"&token={DEMO_ELDER_DEVICE_TOKEN}")
    assert r.status_code == 200 and r.content == data

    # Revalidation with the ETag is a cheap 304.
    r2 = client.get(voice["voice_url"], headers={**ELDER, "If-None-Match": r.headers["etag"]})
    assert r2.status_code == 304


def test_cross_elder_access_is_blocked():
    other_eid, other_token = add_second_elder()
    other_voice = upload("medicine", make_wav(3), eid=other_eid).json()
    mine = upload("medicine", make_wav(2)).json()

    # This household's elder and family devices can't fetch the other elder's clip...
    assert client.get(other_voice["voice_url"], headers=ELDER).status_code == 404
    assert client.get(other_voice["voice_url"], headers=FAMILY).status_code == 404
    # ...and the other elder's device can't fetch ours, but can fetch its own.
    other = {"Authorization": f"Bearer {other_token}"}
    assert client.get(mine["voice_url"], headers=other).status_code == 404
    assert client.get(other_voice["voice_url"], headers=other).status_code == 200

    # Each device's schedule only ever points at its own elder's recording.
    for item in client.get("/api/schedule", headers=ELDER).json()["items"]:
        if item["kind"] == "dose":
            assert item["voice_url"] == mine["voice_url"]
    for item in client.get("/api/schedule", headers=other).json()["items"]:
        if item["kind"] == "dose":
            assert item["voice_url"] == other_voice["voice_url"]

    # Listings are per elder too.
    listed = client.get(f"/api/elders/{other_eid}/reminder-voices", headers=CG).json()["voices"]
    assert [v["id"] for v in listed] == [other_voice["id"]]


# --- schedule fields ------------------------------------------------------


def test_schedule_items_carry_null_voice_fields_when_nothing_is_recorded():
    items = client.get("/api/schedule?days=2", headers=ELDER).json()["items"]
    assert {i["kind"] for i in items} == {"dose", "checkin"}
    for item in items:
        assert item["voice_url"] is None
        assert item["voice_version"] is None


def test_schedule_per_medicine_recording_overrides_generic_and_checkins_are_per_slot():
    meds = medicine_ids()
    assert len(meds) >= 2
    generic = upload("medicine", make_wav(2)).json()
    specific = upload("medicine", make_wav(3), medicine_id=meds[0]).json()
    morning = upload("checkin_morning", make_wav(4)).json()
    assert len({generic["voice_version"], specific["voice_version"], morning["voice_version"]}) == 3

    with SessionLocal() as session:
        from app.models import Dose, Checkin
        dose_med = {d.id: d.medicine_id for d in session.query(Dose).all()}
        checkin_slot = {c.id: c.slot for c in session.query(Checkin).all()}

    items = client.get("/api/schedule?days=2", headers=ELDER).json()["items"]
    seen = set()
    for item in items:
        if item["kind"] == "dose":
            expected = specific if dose_med[item["ref_id"]] == meds[0] else generic
            seen.add("specific" if expected is specific else "generic")
        elif checkin_slot[item["ref_id"]] == "morning":
            expected = morning
            seen.add("morning")
        else:
            assert item["voice_url"] is None and item["voice_version"] is None
            seen.add("evening")
            continue
        assert item["voice_url"] == expected["voice_url"]
        assert item["voice_version"] == expected["voice_version"]
    assert {"specific", "generic", "morning", "evening"} <= seen


def test_voice_changes_bump_schedule_version():
    v1 = client.get("/api/schedule", headers=ELDER).json()["schedule_version"]
    upload("checkin_evening", make_wav(2))
    v2 = client.get("/api/schedule", headers=ELDER).json()["schedule_version"]
    client.delete(f"/api/elders/{elder_id()}/reminder-voices/checkin_evening", headers=CG)
    v3 = client.get("/api/schedule", headers=ELDER).json()["schedule_version"]
    assert v1 < v2 < v3


# --- replace / delete / SSE -------------------------------------------------


def test_replace_changes_version_and_removes_the_old_file():
    first = upload("medicine", make_wav(2))
    assert first.status_code == 201
    second = upload("medicine", make_wav(3))
    assert second.status_code == 200
    assert second.json()["id"] == first.json()["id"]
    assert second.json()["voice_version"] != first.json()["voice_version"]
    assert len(stored_files()) == 1
    # The phone may still hold the old URL; it serves the current clip.
    assert client.get(second.json()["voice_url"], headers=ELDER).content == make_wav(3)

    listed = client.get(f"/api/elders/{elder_id()}/reminder-voices", headers=CG).json()
    assert len(listed["voices"]) == 1
    assert listed["limits"] == {"max_bytes": 1048576, "max_duration_ms": 15000,
                                "formats": ["webm", "ogg", "m4a", "mp3", "wav"]}


def test_delete_removes_row_file_url_and_schedule_reference():
    voice = upload("medicine", make_wav(2)).json()
    url = f"/api/elders/{elder_id()}/reminder-voices/medicine"

    assert client.delete(url, headers=CG).json() == {"ok": True}
    assert stored_files() == []
    assert client.get(voice["voice_url"], headers=ELDER).status_code == 404
    assert client.delete(url, headers=CG).status_code == 404
    for item in client.get("/api/schedule", headers=ELDER).json()["items"]:
        assert item["voice_url"] is None


def test_voice_updated_is_published_to_elder_family_and_caregiver(monkeypatch):
    monkeypatch.setattr(bus, "loop", None)  # deliver synchronously into the queues
    queues = {role: bus.subscribe(role) for role in ("elder", "family", "caregiver")}
    try:
        meds = medicine_ids()
        upload("medicine", make_wav(2), medicine_id=meds[0])
        upload("medicine", make_wav(3), medicine_id=meds[0])
        client.delete(f"/api/elders/{elder_id()}/reminder-voices/medicine", params={"medicine_id": meds[0]}, headers=CG)

        for role, q in queues.items():
            events = []
            while not q.empty():
                events.append(q.get_nowait())
            voice_events = [e["data"] for e in events if e["event"] == "voice_updated"]
            assert [e["action"] for e in voice_events] == ["created", "replaced", "deleted"], role
            assert all(e["elder_id"] == elder_id() and e["kind"] == "medicine" and e["medicine_id"] == meds[0]
                       for e in voice_events)
            assert voice_events[0]["voice_version"] and voice_events[0]["voice_url"]
            assert voice_events[0]["voice_version"] != voice_events[1]["voice_version"]
            assert voice_events[2]["voice_url"] is None and voice_events[2]["voice_version"] is None
            assert any(e["event"] == "schedule_changed" for e in events), role
    finally:
        for role, q in queues.items():
            bus.unsubscribe(role, q)


# --- lifecycle: medicine delete, elder delete, reseed, backup ---------------


def test_deleting_a_medicine_deletes_its_own_recording_but_not_the_generic_one():
    meds = medicine_ids()
    upload("medicine", make_wav(2))
    upload("medicine", make_wav(3), medicine_id=meds[0])
    assert client.delete(f"/api/medicines/{meds[0]}", headers=CG).status_code == 200
    voices = client.get(f"/api/elders/{elder_id()}/reminder-voices", headers=CG).json()["voices"]
    assert [(v["kind"], v["medicine_id"]) for v in voices] == [("medicine", None)]
    assert len(stored_files()) == 1


def test_deleting_an_elder_deletes_its_recordings():
    other_eid, _ = add_second_elder()
    upload("medicine", make_wav(2), eid=other_eid)
    upload("checkin_morning", make_wav(2), eid=other_eid)
    upload("medicine", make_wav(3))  # the household elder's, must survive
    assert (REMINDER_VOICES_DIR / f"elder_{other_eid}").exists()

    with SessionLocal() as session:
        session.query(Device).filter(Device.elder_id == other_eid).delete()
        session.delete(session.get(Elder, other_eid))
        session.commit()
        assert session.query(ReminderVoice).filter(ReminderVoice.elder_id == other_eid).count() == 0
        assert session.query(ReminderVoice).count() == 1

    assert not (REMINDER_VOICES_DIR / f"elder_{other_eid}").exists()
    assert len(stored_files()) == 1


def test_demo_reseed_wipes_recordings():
    upload("medicine", make_wav(2))
    with SessionLocal() as session:
        seed(session)
        assert session.query(ReminderVoice).count() == 0
    assert stored_files() == []


def test_daily_backup_includes_recordings():
    voice = upload("medicine", make_wav(2)).json()
    archive = BACKUPS_DIR / f"reminder-voices-{date.today().isoformat()}.tar.gz"
    archive.unlink(missing_ok=True)

    backup_once()

    assert archive.exists()
    with tarfile.open(archive) as tar:
        names = tar.getnames()
        assert any(n.startswith(f"reminder_voices/elder_{elder_id()}/medicine-") for n in names), names
        member = next(m for m in tar.getmembers() if m.isfile())
        assert tar.extractfile(member).read() == make_wav(2)
    assert voice["voice_version"] in names[0]
