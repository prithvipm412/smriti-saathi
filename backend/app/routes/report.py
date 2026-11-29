import statistics

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db import get_session
from ..clock import virtual_now
from ..models import Alert, Elder
from ..serializers import elder_dict, alert_dict
from ..insights.baseline import recent_metrics

router = APIRouter()

DISCLAIMER = "This summary supports a conversation with a doctor. It is not a diagnosis."


def _summary_en(days: list, alerts: list) -> str:
    if not days:
        return "Not enough data has been collected yet to summarize."
    adherence = statistics.fmean(d.dose_adherence for d in days) * 100
    completion = statistics.fmean(d.checkin_completion for d in days) * 100
    repeats = statistics.fmean(d.repeat_count for d in days)
    critical = sum(1 for a in alerts if a.severity == "critical")
    return (
        f"Over the last {len(days)} days, medicine adherence averaged {adherence:.0f}% and "
        f"check-in completion averaged {completion:.0f}%, with an average of {repeats:.1f} repeated "
        f"questions per day. {len(alerts)} alert(s) were recorded, including {critical} critical alert(s)."
    )


@router.get("/api/report")
def get_report(session: Session = Depends(get_session)):
    days = recent_metrics(session, limit=14)
    elder = session.query(Elder).first()

    from_date = days[0].date if days else virtual_now(session).date().isoformat()
    to_date = days[-1].date if days else virtual_now(session).date().isoformat()

    all_alerts = session.query(Alert).order_by(Alert.created_at.desc()).all()
    alerts = (
        [a for a in all_alerts if from_date <= a.created_at[:10] <= to_date]
        if days else all_alerts
    )

    day_dicts = [
        {
            "date": d.date, "checkin_completion": d.checkin_completion, "dose_adherence": d.dose_adherence,
            "unclear_rate": d.unclear_rate, "repeat_count": d.repeat_count, "game_score": d.game_score,
            "median_latency_ms": d.median_latency_ms,
        }
        for d in days
    ]

    return {
        "range": {"from": from_date, "to": to_date},
        "elder": elder_dict(elder) if elder else None,
        "days": day_dicts,
        "alerts": [alert_dict(session, a) for a in alerts],
        "summary_en": _summary_en(days, alerts),
        "disclaimer": DISCLAIMER,
    }
