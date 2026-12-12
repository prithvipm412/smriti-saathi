from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..auth import get_current_device_or_caregiver_in_home_mode
from ..db import get_session
from ..clock import virtual_now, fmt
from ..models import DailySummary

router = APIRouter()


@router.get("/api/summary/today")
def summary_today(
    session: Session = Depends(get_session),
    _requester=Depends(get_current_device_or_caregiver_in_home_mode),
):
    now = virtual_now(session)
    date_str = now.date().isoformat()
    row = session.query(DailySummary).filter(DailySummary.date == date_str).first()
    if row is None:
        return {
            "date": date_str,
            "generated_at": None,
            "text_en": "Today's summary isn't ready yet.",
            "text_hi": "Aaj ka summary abhi taiyaar nahi hai.",
            "doses_on_time": 0,
            "doses_total": 0,
            "checkins_done": 0,
            "checkins_total": 0,
            "open_alerts": 0,
        }
    return {
        "date": row.date,
        "generated_at": row.generated_at,
        "text_en": row.text_en,
        "text_hi": row.text_hi,
        "doses_on_time": row.doses_on_time,
        "doses_total": row.doses_total,
        "checkins_done": row.checkins_done,
        "checkins_total": row.checkins_total,
        "open_alerts": row.open_alerts,
    }
