from fastapi.testclient import TestClient

from app.main import app
from app.db import SessionLocal
from app.models import GameSession

client = TestClient(app)


def _play_words_until(predicate, max_rounds=20):
    for _ in range(max_rounds):
        nxt = client.get("/api/games/next").json()
        if nxt["type"] != "words":
            continue
        words = [w["display"] for w in nxt["words"]]
        alternatives = [{"text": a, "confidence": 0.9} for a in predicate(words)]
        result = client.post("/api/games/result", json={
            "session_id": nxt["session_id"], "alternatives": alternatives,
        })
        yield nxt, result.json()


def test_games_next_returns_fields_for_its_type():
    nxt = client.get("/api/games/next").json()
    assert nxt["type"] in ("words", "photo", "sequence")
    if nxt["type"] == "words":
        assert "words" in nxt and "filler_question" in nxt
        assert "sequence" not in nxt and "photo" not in nxt
    elif nxt["type"] == "sequence":
        assert "sequence" in nxt
        assert "words" not in nxt and "photo" not in nxt
    else:
        assert "photo" in nxt
        assert "words" not in nxt and "sequence" not in nxt


def test_words_game_full_correct_scores_1():
    rounds = list(_play_words_until(lambda words: words, max_rounds=10))
    assert rounds, "expected at least one words round in 10 tries"
    nxt, result = rounds[0]
    assert result["correct"] == len(nxt["words"])
    assert result["score"] == 1.0
    assert result["praise"] != ""


def test_words_game_zero_correct_gets_gentle_praise():
    rounds = list(_play_words_until(lambda words: ["xyz unrelated gibberish"], max_rounds=10))
    assert rounds
    nxt, result = rounds[0]
    assert result["correct"] == 0
    assert result["praise"] == "Koi baat nahi, kal phir khelenge."


def test_level_increases_after_three_good_sessions():
    session = SessionLocal()
    session.query(GameSession).delete()
    session.commit()

    level = None
    for _ in range(3):
        nxt = client.get("/api/games/next").json()
        while nxt["type"] != "words":
            nxt = client.get("/api/games/next").json()
        words = [w["display"] for w in nxt["words"]]
        result = client.post("/api/games/result", json={
            "session_id": nxt["session_id"],
            "alternatives": [{"text": w, "confidence": 0.9} for w in words],
        }).json()
        level = result["next_level"]

    assert level == 4  # started at 3, +1 after three good sessions


def test_sequence_game_scoring():
    nxt = client.get("/api/games/next").json()
    tries = 0
    while nxt["type"] != "sequence" and tries < 10:
        nxt = client.get("/api/games/next").json()
        tries += 1
    if nxt["type"] != "sequence":
        return
    seq = nxt["sequence"]
    result = client.post("/api/games/result", json={
        "session_id": nxt["session_id"],
        "alternatives": [{"text": " ".join(seq), "confidence": 0.9}],
    }).json()
    assert result["correct"] == len(seq)


def test_photo_naming_scoring():
    nxt = client.get("/api/games/next").json()
    tries = 0
    while nxt["type"] != "photo" and tries < 10:
        nxt = client.get("/api/games/next").json()
        tries += 1
    if nxt["type"] != "photo":
        return
    result = client.post("/api/games/result", json={
        "session_id": nxt["session_id"],
        "alternatives": [{"text": "beta", "confidence": 0.9}],
    }).json()
    assert result["total"] == 1
