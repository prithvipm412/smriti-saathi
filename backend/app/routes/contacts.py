from fastapi import APIRouter, Depends
from pydantic import BaseModel, field_validator
from sqlalchemy.orm import Session

from ..auth import get_current_caregiver_in_home_mode
from ..db import get_session
from ..models import Contact
from ..serializers import contact_dict
from ..audit import log

router = APIRouter()

VALID_ROLES = {"primary", "backup"}


class ContactBody(BaseModel):
    id: int | None = None
    name: str
    relation: str
    phone: str
    role: str

    @field_validator("name", "relation")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v or len(v) > 200:
            raise ValueError("must be 1-200 characters")
        return v

    @field_validator("phone")
    @classmethod
    def _phone_shape(cls, v: str) -> str:
        v = v.strip()
        digits = sum(c.isdigit() for c in v)
        if not (7 <= digits <= 15) or any(c not in "+ -0123456789()" for c in v):
            raise ValueError("phone must be a plausible phone number")
        return v

    @field_validator("role")
    @classmethod
    def _valid_role(cls, v: str) -> str:
        if v not in VALID_ROLES:
            raise ValueError(f"role must be one of {sorted(VALID_ROLES)}")
        return v


@router.get("/api/contacts")
def list_contacts(session: Session = Depends(get_session)):
    contacts = session.query(Contact).order_by(Contact.id).all()
    return [contact_dict(c) for c in contacts]


@router.put("/api/contacts")
def update_contacts(
    body: list[ContactBody],
    session: Session = Depends(get_session),
    _caregiver=Depends(get_current_caregiver_in_home_mode),
):
    session.query(Contact).delete()
    for item in body:
        session.add(Contact(name=item.name, relation=item.relation, phone=item.phone, role=item.role))
    session.commit()
    log(session, actor="caregiver", action="contacts.update", details={"count": len(body)})
    contacts = session.query(Contact).order_by(Contact.id).all()
    return [contact_dict(c) for c in contacts]
