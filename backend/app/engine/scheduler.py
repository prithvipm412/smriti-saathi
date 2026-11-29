from datetime import datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..clock import fmt
from ..models import Medicine, Dose, Checkin, Settings


def _insert_dose(session: Session, medicine_id: int, scheduled_at: datetime) -> bool:
    dose = Dose(medicine_id=medicine_id, scheduled_at=fmt(scheduled_at), status="pending")
    session.add(dose)
    try:
        session.commit()
        return True
    except IntegrityError:
        session.rollback()
        return False


def _insert_checkin(session: Session, slot: str, scheduled_at: datetime) -> bool:
    checkin = Checkin(slot=slot, scheduled_at=fmt(scheduled_at), status="pending")
    session.add(checkin)
    try:
        session.commit()
        return True
    except IntegrityError:
        session.rollback()
        return False


def materialize_doses(session: Session, now: datetime, window_hours: int = 24) -> None:
    window_end = now + timedelta(hours=window_hours)
    base_day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    medicines = session.query(Medicine).filter(Medicine.active == True).all()  # noqa: E712
    for med in medicines:
        for hhmm in med.times:
            h, m = (int(x) for x in hhmm.split(":"))
            for day_offset in (0, 1):
                candidate = (base_day + timedelta(days=day_offset)).replace(hour=h, minute=m)
                if now <= candidate <= window_end:
                    _insert_dose(session, med.id, candidate)


def materialize_checkins(session: Session, now: datetime, window_hours: int = 24) -> None:
    window_end = now + timedelta(hours=window_hours)
    base_day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    settings = session.query(Settings).first()
    if settings is None:
        return
    slots = [("morning", settings.checkin_morning), ("evening", settings.checkin_evening)]
    for day_offset in (0, 1):
        for slot, hhmm in slots:
            h, m = (int(x) for x in hhmm.split(":"))
            candidate = (base_day + timedelta(days=day_offset)).replace(hour=h, minute=m)
            if now <= candidate <= window_end:
                _insert_checkin(session, slot, candidate)
