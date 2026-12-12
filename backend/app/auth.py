import secrets
import time

import bcrypt
from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session

from .config import APP_MODE, CAREGIVER_TOKEN_PREFIX, DEVICE_TOKEN_PREFIX
from .db import get_session
from .models import Caregiver, CaregiverToken, Device

LOGIN_MAX_ATTEMPTS = 5
LOGIN_WINDOW_SECONDS = 15 * 60

PAIR_CLAIM_MAX_ATTEMPTS = 10
PAIR_CLAIM_WINDOW_SECONDS = 10 * 60

# In-memory login rate limiter: {(email, ip): [timestamps]}. Reset on process
# restart, which is fine for a single-household server.
_login_attempts: dict[tuple[str, str], list[float]] = {}

# In-memory pair-claim rate limiter: {ip: [timestamps]}. A 6-digit code is
# only ~1e6 possibilities over a 10-minute window; without this, an attacker
# who can reach /api/pair/claim (e.g. over an exposed tunnel) could brute
# force a code fast enough to hijack a pairing in progress.
_pair_claim_attempts: dict[str, list[float]] = {}


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def new_caregiver_token() -> str:
    return CAREGIVER_TOKEN_PREFIX + secrets.token_urlsafe(32)


def new_device_token() -> str:
    return DEVICE_TOKEN_PREFIX + secrets.token_urlsafe(32)


def check_login_rate_limit(email: str, client_ip: str) -> None:
    key = (email.lower(), client_ip)
    now = time.time()
    attempts = [t for t in _login_attempts.get(key, []) if now - t < LOGIN_WINDOW_SECONDS]
    if len(attempts) >= LOGIN_MAX_ATTEMPTS:
        raise HTTPException(status_code=429, detail="too many login attempts, try again later")
    _login_attempts[key] = attempts


def record_login_attempt(email: str, client_ip: str) -> None:
    key = (email.lower(), client_ip)
    _login_attempts.setdefault(key, []).append(time.time())


def clear_login_attempts(email: str, client_ip: str) -> None:
    _login_attempts.pop((email.lower(), client_ip), None)


def check_pair_claim_rate_limit(client_ip: str) -> None:
    now = time.time()
    attempts = [t for t in _pair_claim_attempts.get(client_ip, []) if now - t < PAIR_CLAIM_WINDOW_SECONDS]
    if len(attempts) >= PAIR_CLAIM_MAX_ATTEMPTS:
        raise HTTPException(status_code=429, detail="too many pairing attempts, try again later")
    _pair_claim_attempts[client_ip] = attempts


def record_pair_claim_attempt(client_ip: str) -> None:
    _pair_claim_attempts.setdefault(client_ip, []).append(time.time())


def _bearer_token(authorization: str | None) -> str | None:
    if not authorization:
        return None
    parts = authorization.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    return parts[1]


def get_current_caregiver(
    request: Request,
    session: Session = Depends(get_session),
    authorization: str | None = Header(default=None),
    x_device_token: str | None = Header(default=None, alias="X-Device-Token"),
) -> Caregiver:
    token = _bearer_token(authorization) or request.cookies.get("ss_session")
    if not token:
        raise HTTPException(status_code=401, detail="not authenticated")
    row = (
        session.query(CaregiverToken)
        .filter(CaregiverToken.token == token, CaregiverToken.revoked == False)  # noqa: E712
        .first()
    )
    if row is None:
        raise HTTPException(status_code=401, detail="not authenticated")
    caregiver = session.get(Caregiver, row.caregiver_id)
    if caregiver is None:
        raise HTTPException(status_code=401, detail="not authenticated")

    # Optional: a paired caregiver/family phone identifies itself alongside
    # its caregiver login via X-Device-Token. Auth is still the caregiver
    # bearer/cookie above; this is purely so audit logs can say which device
    # made the request. An absent or unrecognized token is not an error.
    request.state.paired_device_id = None
    if x_device_token:
        device = (
            session.query(Device)
            .filter(Device.token == x_device_token, Device.revoked == False)  # noqa: E712
            .first()
        )
        request.state.paired_device_id = device.id if device else None

    return caregiver


def get_current_device(
    session: Session = Depends(get_session),
    authorization: str | None = Header(default=None),
    token: str | None = None,
) -> Device:
    device_token = _bearer_token(authorization) or token
    if not device_token:
        raise HTTPException(status_code=401, detail="device not paired")
    row = (
        session.query(Device)
        .filter(Device.token == device_token, Device.revoked == False)  # noqa: E712
        .first()
    )
    if row is None:
        raise HTTPException(status_code=401, detail="device not paired")
    return row


def get_current_device_or_caregiver(
    request: Request,
    session: Session = Depends(get_session),
    authorization: str | None = Header(default=None),
    token: str | None = None,
) -> Device | Caregiver:
    """Accepts either a device token (elder/family) or a caregiver session/bearer
    token — for routes the mobile contract opens to both, like /api/schedule."""
    bearer = _bearer_token(authorization) or token
    if bearer:
        device = (
            session.query(Device)
            .filter(Device.token == bearer, Device.revoked == False)  # noqa: E712
            .first()
        )
        if device is not None:
            return device
        caregiver_token = (
            session.query(CaregiverToken)
            .filter(CaregiverToken.token == bearer, CaregiverToken.revoked == False)  # noqa: E712
            .first()
        )
        if caregiver_token is not None:
            caregiver = session.get(Caregiver, caregiver_token.caregiver_id)
            if caregiver is not None:
                return caregiver

    cookie_token = request.cookies.get("ss_session")
    if cookie_token:
        row = (
            session.query(CaregiverToken)
            .filter(CaregiverToken.token == cookie_token, CaregiverToken.revoked == False)  # noqa: E712
            .first()
        )
        if row is not None:
            caregiver = session.get(Caregiver, row.caregiver_id)
            if caregiver is not None:
                return caregiver

    raise HTTPException(status_code=401, detail="not authenticated")


def get_current_device_or_caregiver_in_home_mode(
    request: Request,
    session: Session = Depends(get_session),
    authorization: str | None = Header(default=None),
    token: str | None = None,
) -> Device | Caregiver | None:
    """Same as get_current_device_or_caregiver, but only enforced in home
    mode — matching GET /api/stream's _authorized(). Demo mode has exactly
    one household and no real pairing boundary to protect, and the plain web
    demo never pairs a device or logs in a caregiver at all, so routes using
    this (e.g. /api/summary/today) must stay reachable there."""
    if APP_MODE != "home":
        return None
    return get_current_device_or_caregiver(request, session, authorization, token)


def get_current_caregiver_in_home_mode(
    request: Request,
    session: Session = Depends(get_session),
    authorization: str | None = Header(default=None),
) -> Caregiver | None:
    """Caregiver-only (no device token accepted), and only enforced in home
    mode. For pure caregiver actions that have no legitimate elder-device
    caller — creating/editing medicines, settings, contacts, family photos,
    voice messages — so a stranger who finds a home-mode server's URL can't
    rewrite the household's medicine schedule or settings. Demo mode is
    intentionally left open, same as every other route here, since the demo
    server is single-household and throwaway."""
    if APP_MODE != "home":
        return None
    return get_current_caregiver(request, session, authorization)
