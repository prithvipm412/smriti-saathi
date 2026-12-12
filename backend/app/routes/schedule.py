from datetime import timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..auth import get_current_device_or_caregiver
from ..clock import fmt, virtual_now
from ..config import HOUSEHOLD_TZ_NAME
from ..db import get_session
from ..models import Dose, Checkin, Medicine
from ..schedule_version import get_schedule_version

router = APIRouter()


@router.get("/api/schedule")
def get_schedule(
    days: int = Query(default=2, ge=1, le=14),
    session: Session = Depends(get_session),
    _requester=Depends(get_current_device_or_caregiver),
):
    now = virtual_now(session)
    window_end = now + timedelta(days=days)

    doses = (
        session.query(Dose)
        .filter(Dose.scheduled_at >= fmt(now), Dose.scheduled_at < fmt(window_end))
        .order_by(Dose.scheduled_at)
        .all()
    )
    checkins = (
        session.query(Checkin)
        .filter(Checkin.scheduled_at >= fmt(now), Checkin.scheduled_at < fmt(window_end))
        .order_by(Checkin.scheduled_at)
        .all()
    )

    items = []
    for dose in doses:
        med = session.get(Medicine, dose.medicine_id)
        items.append(
            {
                "id": f"dose:{dose.id}",
                "kind": "dose",
                "ref_id": dose.id,
                "title": med.name if med else "Dawai",
                "scheduled_at": dose.scheduled_at,
            }
        )
    for checkin in checkins:
        title = "Subah ka check-in" if checkin.slot == "morning" else "Shaam ka check-in"
        items.append(
            {
                "id": f"checkin:{checkin.id}",
                "kind": "checkin",
                "ref_id": checkin.id,
                "title": title,
                "scheduled_at": checkin.scheduled_at,
            }
        )
    items.sort(key=lambda it: it["scheduled_at"])

    return {
        "schedule_version": get_schedule_version(session),
        "virtual_now": fmt(now),
        "household_tz": HOUSEHOLD_TZ_NAME,
        "items": items,
    }
