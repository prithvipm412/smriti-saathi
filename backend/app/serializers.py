from sqlalchemy.orm import Session

from .models import DoseStep, AlertStep, Medicine


def elder_dict(elder) -> dict:
    return {
        "id": elder.id,
        "name": elder.name,
        "address_term": elder.address_term,
        "language": elder.language,
        "photo_url": elder.photo_url,
        "paused": elder.paused,
        "consent_given": elder.consent_given,
    }


def dose_dict(session: Session, dose, medicine_name: str | None = None) -> dict:
    if medicine_name is None:
        med = session.get(Medicine, dose.medicine_id)
        medicine_name = med.name if med else "Dawai"
    steps = session.query(DoseStep).filter(DoseStep.dose_id == dose.id).order_by(DoseStep.executed_at).all()
    return {
        "id": dose.id,
        "medicine_id": dose.medicine_id,
        "medicine_name": medicine_name,
        "scheduled_at": dose.scheduled_at,
        "status": dose.status,
        "steps": [{"step": s.step, "executed_at": s.executed_at} for s in steps],
    }


def checkin_dict(checkin) -> dict:
    return {
        "id": checkin.id,
        "slot": checkin.slot,
        "scheduled_at": checkin.scheduled_at,
        "status": checkin.status,
        "answers": {
            "ate": checkin.ate,
            "mood": checkin.mood,
            "needs_help": checkin.needs_help,
        },
    }


NEXT_ACTIONS_BY_KIND = {
    "missed_dose": [
        {"label": "Call Mummy", "action": "call_elder"},
        {"label": "Open medicines", "action": "open_meds"},
        {"label": "Mark handled", "action": "mark_handled"},
    ],
    "declined_dose": [
        {"label": "Call Mummy", "action": "call_elder"},
        {"label": "Open medicines", "action": "open_meds"},
        {"label": "Mark handled", "action": "mark_handled"},
    ],
    "missed_checkin": [
        {"label": "Call Mummy", "action": "call_elder"},
        {"label": "Mark handled", "action": "mark_handled"},
    ],
    "distress": [
        {"label": "Call Mummy", "action": "call_elder"},
        {"label": "Call backup", "action": "call_backup"},
        {"label": "Mark handled", "action": "mark_handled"},
    ],
    "family_question": [
        {"label": "Send voice message", "action": "send_message"},
        {"label": "Mark handled", "action": "mark_handled"},
    ],
    "device_offline": [
        {"label": "Mark handled", "action": "mark_handled"},
    ],
}


def alert_dict(session: Session, alert) -> dict:
    steps = session.query(AlertStep).filter(AlertStep.alert_id == alert.id).order_by(AlertStep.executed_at).all()
    return {
        "id": alert.id,
        "kind": alert.kind,
        "severity": alert.severity,
        "reason": alert.reason,
        "reason_hi": alert.reason_hi,
        "status": alert.status,
        "created_at": alert.created_at,
        "ack_at": alert.ack_at,
        "handled_at": alert.handled_at,
        "steps": [{"step": s.step, "executed_at": s.executed_at} for s in steps],
        "source_ref": {"type": alert.source_ref_type, "id": alert.source_ref_id},
        "distress_source": alert.distress_source,
        "next_actions": NEXT_ACTIONS_BY_KIND.get(alert.kind, [{"label": "Mark handled", "action": "mark_handled"}]),
    }


def medicine_dict(med) -> dict:
    return {"id": med.id, "name": med.name, "times": med.times, "active": med.active}


def settings_dict(s) -> dict:
    return {
        "checkin_times": {"morning": s.checkin_morning, "evening": s.checkin_evening},
        "quiet_hours": {"start": s.quiet_start, "end": s.quiet_end},
        "sensitivity": s.sensitivity,
        "address_term": s.address_term,
        "language": s.language,
    }


def contact_dict(c) -> dict:
    return {"id": c.id, "name": c.name, "relation": c.relation, "phone": c.phone, "role": c.role}


def family_dict(fm) -> dict:
    return {
        "id": fm.id, "name": fm.name, "relation": fm.relation, "aliases": fm.aliases,
        "photo_url": f"/api/family/{fm.id}/photo",
    }
