from datetime import timedelta

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db import get_session
from ..models import Elder, Dose, Checkin, Alert, RepeatEvent, DailyMetric
from ..serializers import elder_dict, dose_dict, checkin_dict, alert_dict
from ..clock import virtual_now, fmt
from ..events import bus
from ..insights.baseline import compute_baseline, recent_metrics

router = APIRouter()


@router.get("/api/today")
def get_today(session: Session = Depends(get_session)):
    now = virtual_now(session)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    today_end = today_start + timedelta(days=1)

    elder = session.query(Elder).first()

    doses = (
        session.query(Dose)
        .filter(Dose.scheduled_at >= fmt(today_start), Dose.scheduled_at < fmt(today_end))
        .order_by(Dose.scheduled_at)
        .all()
    )
    checkins = (
        session.query(Checkin)
        .filter(Checkin.scheduled_at >= fmt(today_start), Checkin.scheduled_at < fmt(today_end))
        .order_by(Checkin.scheduled_at)
        .all()
    )
    repeat_count = (
        session.query(RepeatEvent)
        .filter(RepeatEvent.occurred_at >= fmt(today_start), RepeatEvent.occurred_at < fmt(today_end))
        .count()
    )
    open_alerts = (
        session.query(Alert)
        .filter(Alert.status != "handled")
        .order_by(Alert.created_at.desc())
        .all()
    )

    return {
        "date": today_start.date().isoformat(),
        "virtual_now": fmt(now),
        "elder": elder_dict(elder) if elder else None,
        "device_online": bus.connected_count("elder") > 0,
        "doses": [dose_dict(session, d) for d in doses],
        "checkins": [checkin_dict(c) for c in checkins],
        "repeat_count": repeat_count,
        "open_alerts": [alert_dict(session, a) for a in open_alerts],
    }


@router.get("/api/week")
def get_week(session: Session = Depends(get_session)):
    rows = recent_metrics(session, limit=14)
    days = [
        {
            "date": r.date,
            "checkin_completion": r.checkin_completion,
            "dose_adherence": r.dose_adherence,
            "unclear_rate": r.unclear_rate,
            "repeat_count": r.repeat_count,
            "game_score": r.game_score,
            "median_latency_ms": r.median_latency_ms,
        }
        for r in rows
    ]
    baseline = compute_baseline(session)
    return {"days": days, "baseline": baseline}
