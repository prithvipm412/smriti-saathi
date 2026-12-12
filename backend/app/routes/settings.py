from fastapi import APIRouter, Depends
from pydantic import BaseModel, field_validator
from sqlalchemy.orm import Session

from ..auth import get_current_caregiver_in_home_mode
from ..db import get_session
from ..models import Settings, Elder
from ..serializers import settings_dict
from ..audit import log
from ..schedule_version import bump_schedule_version
from ..validation import validate_hhmm

router = APIRouter()

VALID_SENSITIVITY = {"low", "normal", "high"}
VALID_LANGUAGE = {"hi-IN", "en-IN"}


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

    @field_validator("morning", "evening")
    @classmethod
    def _valid_time(cls, v: str) -> str:
        return validate_hhmm(v)


class QuietHours(BaseModel):
    start: str
    end: str

    @field_validator("start", "end")
    @classmethod
    def _valid_time(cls, v: str) -> str:
        return validate_hhmm(v)


class SettingsBody(BaseModel):
    checkin_times: CheckinTimes
    quiet_hours: QuietHours
    sensitivity: str
    address_term: str
    language: str

    @field_validator("sensitivity")
    @classmethod
    def _valid_sensitivity(cls, v: str) -> str:
        if v not in VALID_SENSITIVITY:
            raise ValueError(f"sensitivity must be one of {sorted(VALID_SENSITIVITY)}")
        return v

    @field_validator("language")
    @classmethod
    def _valid_language(cls, v: str) -> str:
        if v not in VALID_LANGUAGE:
            raise ValueError(f"language must be one of {sorted(VALID_LANGUAGE)}")
        return v

    @field_validator("address_term")
    @classmethod
    def _address_term_not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v or len(v) > 100:
            raise ValueError("address_term must be 1-100 characters")
        return v


@router.put("/api/settings")
def update_settings(
    body: SettingsBody,
    session: Session = Depends(get_session),
    _caregiver=Depends(get_current_caregiver_in_home_mode),
):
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
