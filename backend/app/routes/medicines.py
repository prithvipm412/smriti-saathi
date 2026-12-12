from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, field_validator
from sqlalchemy.orm import Session

from ..auth import get_current_caregiver_in_home_mode
from ..db import get_session
from ..models import Medicine
from ..serializers import medicine_dict
from ..audit import log
from ..schedule_version import bump_schedule_version
from ..validation import validate_hhmm
from ..reminder_voices import delete_medicine_voices, publish_voice_updated

router = APIRouter()


class MedicineBody(BaseModel):
    name: str
    times: list[str]

    @field_validator("name")
    @classmethod
    def _name_not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v or len(v) > 200:
            raise ValueError("name must be 1-200 characters")
        return v

    @field_validator("times")
    @classmethod
    def _times_valid(cls, v: list[str]) -> list[str]:
        if not v:
            raise ValueError("at least one time is required")
        return [validate_hhmm(t) for t in v]


@router.get("/api/medicines")
def list_medicines(session: Session = Depends(get_session)):
    meds = session.query(Medicine).order_by(Medicine.id).all()
    return [medicine_dict(m) for m in meds]


@router.post("/api/medicines")
def create_medicine(
    body: MedicineBody,
    session: Session = Depends(get_session),
    _caregiver=Depends(get_current_caregiver_in_home_mode),
):
    med = Medicine(name=body.name, times=body.times, active=True)
    session.add(med)
    session.commit()
    log(session, actor="caregiver", action="medicine.create", details={"id": med.id, "name": med.name})
    bump_schedule_version(session)
    return medicine_dict(med)


@router.put("/api/medicines/{medicine_id}")
def update_medicine(
    medicine_id: int,
    body: MedicineBody,
    session: Session = Depends(get_session),
    _caregiver=Depends(get_current_caregiver_in_home_mode),
):
    med = session.get(Medicine, medicine_id)
    if med is None:
        raise HTTPException(status_code=404, detail="Medicine not found")
    med.name = body.name
    med.times = body.times
    session.commit()
    log(session, actor="caregiver", action="medicine.update", details={"id": med.id})
    bump_schedule_version(session)
    return medicine_dict(med)


@router.delete("/api/medicines/{medicine_id}")
def delete_medicine(
    medicine_id: int,
    session: Session = Depends(get_session),
    _caregiver=Depends(get_current_caregiver_in_home_mode),
):
    med = session.get(Medicine, medicine_id)
    if med is None:
        raise HTTPException(status_code=404, detail="Medicine not found")
    session.delete(med)
    removed_voices = delete_medicine_voices(session, [medicine_id])
    session.commit()
    log(session, actor="caregiver", action="medicine.delete", details={"id": medicine_id})
    bump_schedule_version(session)
    for v in removed_voices:
        publish_voice_updated(elder_id=v.elder_id, kind="medicine", medicine_id=medicine_id, action="deleted", voice=None)
    return {"ok": True}
