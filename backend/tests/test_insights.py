from app.db import SessionLocal, Base, engine
from app.seed import seed
from app.insights.change import compute_change
from app.models import DailyMetric

FORBIDDEN_WORDS = ["dementia", "diagnosis", "cognitive score", "decline stage", "alzheimer"]


def fresh_seeded_session():
    Base.metadata.create_all(bind=engine)
    session = SessionLocal()
    seed(session)
    return session


def test_seeded_data_triggers_change_card():
    session = fresh_seeded_session()
    result = compute_change(session)
    assert result["status"] == "changed"
    assert result["card"] is not None
    assert len(result["card"]["what_changed_en"]) >= 1
    assert len(result["card"]["what_changed_hi"]) == len(result["card"]["what_changed_en"])
    assert result["card"]["since"]
    assert result["card"]["next_actions"]


def test_fewer_than_five_baseline_days_shows_learning_message():
    session = fresh_seeded_session()
    # Keep only the most recent 3 days of metrics -> not enough for a baseline.
    rows = session.query(DailyMetric).order_by(DailyMetric.date.desc()).all()
    for row in rows[3:]:
        session.delete(row)
    session.commit()

    result = compute_change(session)
    assert result["status"] == "learning"
    assert result["card"] is None
    assert result["learning_progress"]["need"] == 5
    assert result["learning_progress"]["have"] < 5


def _collect_strings(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from _collect_strings(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _collect_strings(v)


def test_forbidden_words_never_appear():
    session = fresh_seeded_session()
    result = compute_change(session)
    text = " ".join(_collect_strings(result)).lower()
    for word in FORBIDDEN_WORDS:
        assert word not in text


def test_normal_status_when_no_anomaly():
    session = fresh_seeded_session()
    # Flatten every day to the same stable values -> nothing should flag.
    for row in session.query(DailyMetric).all():
        row.checkin_completion = 1.0
        row.dose_adherence = 1.0
        row.unclear_rate = 0.03
        row.repeat_count = 0
        row.game_score = 0.8
        row.median_latency_ms = 2100
    session.commit()

    result = compute_change(session)
    assert result["status"] == "normal"
    assert result["card"] is None
