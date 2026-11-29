import statistics
from datetime import datetime

from sqlalchemy.orm import Session

from ..clock import parse
from ..models import Dose, Checkin, RepeatEvent, GameSession, Answer, DailyMetric


def _same_day(iso_str: str, date_str: str) -> bool:
    return iso_str[:10] == date_str


def compute_metrics_for_day(session: Session, date_str: str) -> dict:
    doses = [d for d in session.query(Dose).all() if _same_day(d.scheduled_at, date_str)]
    checkins = [c for c in session.query(Checkin).all() if _same_day(c.scheduled_at, date_str)]
    repeats = [r for r in session.query(RepeatEvent).all() if _same_day(r.occurred_at, date_str)]
    games = [g for g in session.query(GameSession).all() if g.completed and _same_day(g.created_at, date_str)]
    answers = [a for a in session.query(Answer).all() if _same_day(a.answered_at, date_str)]

    if checkins:
        completed = sum(1 for c in checkins if c.status == "completed")
        checkin_completion = round(completed / len(checkins), 2)
    else:
        checkin_completion = 1.0

    if doses:
        confirmed = sum(1 for d in doses if d.status == "confirmed")
        dose_adherence = round(confirmed / len(doses), 2)
    else:
        dose_adherence = 1.0

    structured_answers = [a for a in answers if a.state in ("confirmed", "declined", "unclear")]
    if structured_answers:
        unclear = sum(1 for a in structured_answers if a.state == "unclear")
        unclear_rate = round(unclear / len(structured_answers), 2)
    else:
        unclear_rate = 0.0

    repeat_count = len(repeats)

    game_score = round(games[-1].score, 2) if games else None

    latencies = [a.latency_ms for a in answers if a.latency_ms is not None]
    median_latency_ms = int(statistics.median(latencies)) if latencies else None

    return {
        "checkin_completion": checkin_completion,
        "dose_adherence": dose_adherence,
        "unclear_rate": unclear_rate,
        "repeat_count": repeat_count,
        "game_score": game_score,
        "median_latency_ms": median_latency_ms,
    }


def upsert_daily_metric(session: Session, now: datetime) -> bool:
    """Recompute today's metrics. Returns True if anything changed."""
    date_str = now.date().isoformat()
    values = compute_metrics_for_day(session, date_str)

    row = session.query(DailyMetric).filter(DailyMetric.date == date_str).first()
    if row is None:
        row = DailyMetric(date=date_str, **values)
        session.add(row)
        session.commit()
        return True

    changed = any(getattr(row, k) != v for k, v in values.items())
    if changed:
        for k, v in values.items():
            setattr(row, k, v)
        session.commit()
    return changed
