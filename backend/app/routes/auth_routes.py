from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..auth import (
    check_login_rate_limit,
    clear_login_attempts,
    get_current_caregiver,
    hash_password,
    new_caregiver_token,
    record_login_attempt,
    verify_password,
)
from ..clock import fmt, virtual_now
from ..db import get_session
from ..models import Caregiver, CaregiverToken
from ..audit import log

router = APIRouter()

SESSION_COOKIE = "ss_session"


class RegisterBody(BaseModel):
    email: str
    password: str
    name: str


@router.post("/api/auth/register")
def register(body: RegisterBody, session: Session = Depends(get_session)):
    if session.query(Caregiver).first() is not None:
        raise HTTPException(status_code=409, detail="a caregiver account already exists")
    if len(body.password) < 8:
        raise HTTPException(status_code=400, detail="password must be at least 8 characters")

    caregiver = Caregiver(
        email=body.email.lower().strip(),
        name=body.name,
        password_hash=hash_password(body.password),
        created_at=fmt(virtual_now(session)),
    )
    session.add(caregiver)
    session.commit()
    log(session, actor="caregiver", action="auth.register", details={"email": caregiver.email})
    return {"ok": True}


class LoginBody(BaseModel):
    email: str
    password: str


@router.post("/api/auth/login")
def login(body: LoginBody, request: Request, response: Response, session: Session = Depends(get_session)):
    client_ip = request.client.host if request.client else "unknown"
    email = body.email.lower().strip()
    check_login_rate_limit(email, client_ip)

    caregiver = session.query(Caregiver).filter(Caregiver.email == email).first()
    if caregiver is None or not verify_password(body.password, caregiver.password_hash):
        record_login_attempt(email, client_ip)
        raise HTTPException(status_code=401, detail="invalid email or password")

    clear_login_attempts(email, client_ip)
    token = new_caregiver_token()
    session.add(CaregiverToken(token=token, caregiver_id=caregiver.id, created_at=fmt(virtual_now(session))))
    session.commit()
    response.set_cookie(SESSION_COOKIE, token, httponly=True, samesite="lax")
    log(session, actor="caregiver", action="auth.login", details={"caregiver_id": caregiver.id})
    return {"token": token, "caregiver": {"id": caregiver.id, "email": caregiver.email, "name": caregiver.name}}


@router.post("/api/auth/logout")
def logout(
    request: Request,
    response: Response,
    session: Session = Depends(get_session),
    caregiver: Caregiver = Depends(get_current_caregiver),
):
    token = None
    authorization = request.headers.get("authorization")
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1]
    else:
        token = request.cookies.get(SESSION_COOKIE)
    if token:
        session.query(CaregiverToken).filter(CaregiverToken.token == token).update({"revoked": True})
        session.commit()
    response.delete_cookie(SESSION_COOKIE)
    log(session, actor="caregiver", action="auth.logout", details={"caregiver_id": caregiver.id})
    return {"ok": True}


@router.get("/api/me")
def me(caregiver: Caregiver = Depends(get_current_caregiver)):
    return {"id": caregiver.id, "email": caregiver.email, "name": caregiver.name}
