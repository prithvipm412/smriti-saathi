from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..db import get_session
from ..models import Medicine
from ..serializers import medicine_dict
from ..audit import log
from ..schedule_version import bump_schedule_version

router = APIRouter()


class MedicineBody(BaseModel):
    name: str
    times: list[str]


@router.get("/api/medicines")
def list_medicines(session: Session = Depends(get_session)):
    meds = session.query(Medicine).order_by(Medicine.id).all()
    return [medicine_dict(m) for m in meds]


@router.post("/api/medicines")
def create_medicine(body: MedicineBody, session: Session = Depends(get_session)):
    med = Medicine(name=body.name, times=body.times, active=True)
    session.add(med)
    session.commit()
    log(session, actor="caregiver", action="medicine.create", details={"id": med.id, "name": med.name})
    bump_schedule_version(session)
    return medicine_dict(med)


@router.put("/api/medicines/{medicine_id}")
def update_medicine(medicine_id: int, body: MedicineBody, session: Session = Depends(get_session)):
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
def delete_medicine(medicine_id: int, session: Session = Depends(get_session)):
    med = session.get(Medicine, medicine_id)
    if med is None:
        raise HTTPException(status_code=404, detail="Medicine not found")
    session.delete(med)
    session.commit()
    log(session, actor="caregiver", action="medicine.delete", details={"id": medicine_id})
    bump_schedule_version(session)
    return {"ok": True}
