"""Optional Firebase Cloud Messaging sender.

Disabled cleanly whenever FCM_SERVICE_ACCOUNT_PATH is unset or the file is missing —
callers should check fcm_configured() (or just call send_fcm, which no-ops) rather than
assume credentials exist.
"""
import json

import httpx

from .config import FCM_SERVICE_ACCOUNT_PATH

_credentials = None
_project_id = None


def fcm_configured() -> bool:
    return bool(FCM_SERVICE_ACCOUNT_PATH)


def _load_credentials():
    global _credentials, _project_id
    if _credentials is not None or not fcm_configured():
        return _credentials
    try:
        from google.auth.transport.requests import Request
        from google.oauth2 import service_account

        with open(FCM_SERVICE_ACCOUNT_PATH) as f:
            info = json.load(f)
        _project_id = info.get("project_id")
        creds = service_account.Credentials.from_service_account_info(
            info, scopes=["https://www.googleapis.com/auth/firebase.messaging"]
        )
        creds.refresh(Request())
        _credentials = creds
    except Exception:
        _credentials = None
    return _credentials


def send_fcm(fcm_token: str, title: str, body: str, data: dict | None = None) -> bool:
    """Best-effort send; returns True on success, False (never raises) otherwise."""
    if not fcm_configured():
        return False
    creds = _load_credentials()
    if creds is None or not _project_id:
        return False
    try:
        from google.auth.transport.requests import Request

        creds.refresh(Request())
        url = f"https://fcm.googleapis.com/v1/projects/{_project_id}/messages:send"
        payload = {
            "message": {
                "token": fcm_token,
                "notification": {"title": title, "body": body},
                "data": {k: str(v) for k, v in (data or {}).items()},
            }
        }
        resp = httpx.post(
            url,
            json=payload,
            headers={"Authorization": f"Bearer {creds.token}"},
            timeout=10,
        )
        return resp.status_code == 200
    except Exception:
        return False
