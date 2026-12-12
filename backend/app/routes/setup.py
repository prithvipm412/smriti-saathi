from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..auth import get_current_caregiver
from ..clock import fmt, virtual_now
from ..db import get_session
from ..models import Caregiver, Consent, Contact, Elder, Medicine, Settings
from ..audit import log
from ..schedule_version import bump_schedule_version

router = APIRouter()


class MedicineInput(BaseModel):
    name: str
    times: list[str]


class ContactInput(BaseModel):
    name: str
    relation: str
    phone: str
    role: str


class CheckinTimesInput(BaseModel):
    morning: str
    evening: str


class QuietHoursInput(BaseModel):
    start: str
    end: str


class SetupBody(BaseModel):
    elder_name: str
    address_term: str
    language: str
    medicines: list[MedicineInput]
    checkin_times: CheckinTimesInput
    quiet_hours: QuietHoursInput
    contacts: list[ContactInput]
    consent_given: bool


@router.post("/api/setup")
def run_setup(
    body: SetupBody,
    session: Session = Depends(get_session),
    caregiver: Caregiver = Depends(get_current_caregiver),
):
    if session.query(Elder).first() is not None:
        raise HTTPException(status_code=409, detail="household is already set up")

    now = virtual_now(session)

    elder = Elder(
        name=body.elder_name,
        address_term=body.address_term,
        language=body.language,
        photo_url=None,
        paused=False,
        consent_given=body.consent_given,
    )
    session.add(elder)

    for med in body.medicines:
        session.add(Medicine(name=med.name, times=med.times, active=True))

    for contact in body.contacts:
        session.add(Contact(name=contact.name, relation=contact.relation, phone=contact.phone, role=contact.role))

    settings = session.query(Settings).first() or Settings()
    settings.checkin_morning = body.checkin_times.morning
    settings.checkin_evening = body.checkin_times.evening
    settings.quiet_start = body.quiet_hours.start
    settings.quiet_end = body.quiet_hours.end
    settings.address_term = body.address_term
    settings.language = body.language
    session.add(settings)

    session.add(Consent(given=body.consent_given, method="button", at=fmt(now)))

    session.commit()
    log(session, actor="caregiver", action="setup.complete", details={"caregiver_id": caregiver.id})
    bump_schedule_version(session)
    return {"ok": True}
