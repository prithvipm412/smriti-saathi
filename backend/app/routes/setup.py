from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..auth import get_current_caregiver
from ..clock import fmt, virtual_now
from ..db import get_session
from ..models import Caregiver, Consent, Contact, Device, Elder, Medicine, Settings
from ..audit import log
from ..schedule_version import bump_schedule_version
from ..reminder_voices import delete_medicine_voices

router = APIRouter()


class ElderInput(BaseModel):
    name: str
    address_term: str
    language: str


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


class ConsentInput(BaseModel):
    given: bool
    method: str


class SetupBody(BaseModel):
    elder: ElderInput
    medicines: list[MedicineInput]
    checkin_times: CheckinTimesInput
    quiet_hours: QuietHoursInput
    contacts: list[ContactInput]
    consent: ConsentInput


@router.post("/api/setup")
def run_setup(
    body: SetupBody,
    request: Request,
    session: Session = Depends(get_session),
    caregiver: Caregiver = Depends(get_current_caregiver),
):
    # Safe to retry (network drop, duplicate tap) up until a phone has
    # actually paired to this household: each call atomically replaces the
    # draft rather than appending to it, so retries never duplicate
    # medicines/contacts. Once a device is paired, setup is locked to avoid
    # wiping a live household by mistake.
    if session.query(Device).first() is not None:
        raise HTTPException(status_code=409, detail="household already has a paired device")

    now = virtual_now(session)

    elder = session.query(Elder).first()
    if elder is None:
        elder = Elder(
            name=body.elder.name,
            address_term=body.elder.address_term,
            language=body.elder.language,
            photo_url=None,
            paused=False,
            consent_given=body.consent.given,
        )
        session.add(elder)
    else:
        elder.name = body.elder.name
        elder.address_term = body.elder.address_term
        elder.language = body.elder.language
        elder.consent_given = body.consent.given

    # New medicine rows get new ids, so per-medicine recordings would
    # point at nothing; the generic medicine/check-in recordings stay.
    delete_medicine_voices(session)
    session.query(Medicine).delete()
    for med in body.medicines:
        session.add(Medicine(name=med.name, times=med.times, active=True))

    session.query(Contact).delete()
    for contact in body.contacts:
        session.add(Contact(name=contact.name, relation=contact.relation, phone=contact.phone, role=contact.role))

    settings = session.query(Settings).first() or Settings()
    settings.checkin_morning = body.checkin_times.morning
    settings.checkin_evening = body.checkin_times.evening
    settings.quiet_start = body.quiet_hours.start
    settings.quiet_end = body.quiet_hours.end
    settings.address_term = body.elder.address_term
    settings.language = body.elder.language
    session.add(settings)

    session.add(Consent(given=body.consent.given, method=body.consent.method, at=fmt(now)))

    session.commit()
    log(session, actor="caregiver", action="setup.complete", details={
        "caregiver_id": caregiver.id,
        "paired_device_id": getattr(request.state, "paired_device_id", None),
    })
    bump_schedule_version(session)
    return {"ok": True}
