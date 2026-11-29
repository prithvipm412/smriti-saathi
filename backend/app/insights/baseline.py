import statistics
from sqlalchemy.orm import Session

from ..models import DailyMetric

METRIC_FIELDS = [
    "checkin_completion", "dose_adherence", "unclear_rate",
    "repeat_count", "game_score", "median_latency_ms",
]

MIN_BASELINE_DAYS = 5


def recent_metrics(session: Session, limit: int = 14) -> list[DailyMetric]:
    rows = session.query(DailyMetric).order_by(DailyMetric.date.desc()).limit(limit).all()
    return list(reversed(rows))


def compute_baseline(session: Session) -> dict | None:
    """Mean/std over the prior up-to-14 days, excluding the most recent 3."""
    rows = recent_metrics(session, limit=17)
    if len(rows) <= 3:
        return None
    baseline_rows = rows[:-3] if len(rows) > 3 else []
    if len(baseline_rows) < MIN_BASELINE_DAYS:
        return None
    baseline = {}
    for field in METRIC_FIELDS:
        values = [getattr(r, field) for r in baseline_rows if getattr(r, field) is not None]
        if not values:
            continue
        mean = statistics.fmean(values)
        std = statistics.pstdev(values) if len(values) > 1 else 0.0
        baseline[field] = {"mean": round(mean, 3), "std": round(std, 3)}
    return baseline or None


def days_of_baseline_data(session: Session) -> int:
    rows = recent_metrics(session, limit=17)
    return max(0, len(rows) - 3)
