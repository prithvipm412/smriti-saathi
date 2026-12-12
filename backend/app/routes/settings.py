from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..db import get_session
from ..models import Settings, Elder
from ..serializers import settings_dict
from ..audit import log
from ..schedule_version import bump_schedule_version

router = APIRouter()


def _get_settings(session: Session) -> Settings:
    s = session.query(Settings).first()
    if s is None:
        s = Settings()
        session.add(s)
        session.commit()
    return s


@router.get("/api/settings")
def get_settings(session: Session = Depends(get_session)):
    return settings_dict(_get_settings(session))


class CheckinTimes(BaseModel):
    morning: str
    evening: str


class QuietHours(BaseModel):
    start: str
    end: str


class SettingsBody(BaseModel):
    checkin_times: CheckinTimes
    quiet_hours: QuietHours
    sensitivity: str
    address_term: str
    language: str


@router.put("/api/settings")
def update_settings(body: SettingsBody, session: Session = Depends(get_session)):
    s = _get_settings(session)
    times_changed = s.checkin_morning != body.checkin_times.morning or s.checkin_evening != body.checkin_times.evening
    s.checkin_morning = body.checkin_times.morning
    s.checkin_evening = body.checkin_times.evening
    s.quiet_start = body.quiet_hours.start
    s.quiet_end = body.quiet_hours.end
    s.sensitivity = body.sensitivity
    s.address_term = body.address_term
    s.language = body.language
    elder = session.query(Elder).first()
    if elder is not None:
        elder.address_term = body.address_term
        elder.language = body.language
    session.commit()
    log(session, actor="caregiver", action="settings.update", details=body.model_dump())
    if times_changed:
        bump_schedule_version(session)
    return settings_dict(s)
