import secrets
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, field_validator
from sqlalchemy.orm import Session

from ..auth import check_pair_claim_rate_limit, get_current_caregiver, new_device_token, record_pair_claim_attempt
from ..clock import fmt, virtual_now, parse
from ..db import get_session
from ..models import Caregiver, Device, Elder, PairingCode
from ..audit import log

router = APIRouter()

CODE_TTL_MINUTES = 10


def _new_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


@router.post("/api/pair/start")
def pair_start(
    session: Session = Depends(get_session),
    caregiver: Caregiver = Depends(get_current_caregiver),
):
    # Invalidate any previous unclaimed code.
    session.query(PairingCode).filter(PairingCode.claimed == False).update({"claimed": True})  # noqa: E712
    now = virtual_now(session)
    code = _new_code()
    expires_at = now + timedelta(minutes=CODE_TTL_MINUTES)
    row = PairingCode(code=code, created_at=fmt(now), expires_at=fmt(expires_at), claimed=False)
    session.add(row)
    session.commit()
    log(session, actor="caregiver", action="pair.start", details={})
    return {"code": code, "expires_at": fmt(expires_at)}


class ClaimBody(BaseModel):
    code: str
    role: str
    device_name: str

    @field_validator("code")
    @classmethod
    def _code_shape(cls, v: str) -> str:
        if not v.isdigit() or len(v) != 6:
            raise ValueError("code must be 6 digits")
        return v

    @field_validator("device_name")
    @classmethod
    def _device_name_bounded(cls, v: str) -> str:
        v = v.strip()
        if not v or len(v) > 200:
            raise ValueError("device_name must be 1-200 characters")
        return v


@router.post("/api/pair/claim")
def pair_claim(body: ClaimBody, request: Request, session: Session = Depends(get_session)):
    if body.role not in ("elder", "family"):
        raise HTTPException(status_code=400, detail="role must be elder or family")

    client_ip = request.client.host if request.client else "unknown"
    check_pair_claim_rate_limit(client_ip)
    record_pair_claim_attempt(client_ip)

    row = session.query(PairingCode).filter(PairingCode.code == body.code).first()
    if row is None or row.claimed:
        raise HTTPException(status_code=404, detail="code not found")

    now = virtual_now(session)
    if parse(row.expires_at) < now:
        raise HTTPException(status_code=410, detail="code expired")

    row.claimed = True

    if body.role == "elder":
        session.query(Device).filter(Device.role == "elder", Device.revoked == False).update(  # noqa: E712
            {"revoked": True}
        )

    elder = session.query(Elder).order_by(Elder.id).first()
    token = new_device_token()
    device = Device(
        token=token, role=body.role, device_name=body.device_name, paired_at=fmt(now), revoked=False,
        elder_id=elder.id if elder else None,
    )
    session.add(device)
    session.commit()
    log(session, actor="caregiver", action="pair.claim", details={"role": body.role, "device_id": device.id})
    return {
        "device_token": token,
        "role": body.role,
        "household": {"elder_name": elder.name if elder else None},
    }
