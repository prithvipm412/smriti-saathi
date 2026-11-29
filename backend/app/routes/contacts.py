from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..db import get_session
from ..models import Contact
from ..serializers import contact_dict
from ..audit import log

router = APIRouter()


class ContactBody(BaseModel):
    id: int | None = None
    name: str
    relation: str
    phone: str
    role: str


@router.get("/api/contacts")
def list_contacts(session: Session = Depends(get_session)):
    contacts = session.query(Contact).order_by(Contact.id).all()
    return [contact_dict(c) for c in contacts]


@router.put("/api/contacts")
def update_contacts(body: list[ContactBody], session: Session = Depends(get_session)):
    session.query(Contact).delete()
    for item in body:
        session.add(Contact(name=item.name, relation=item.relation, phone=item.phone, role=item.role))
    session.commit()
    log(session, actor="caregiver", action="contacts.update", details={"count": len(body)})
    contacts = session.query(Contact).order_by(Contact.id).all()
    return [contact_dict(c) for c in contacts]
