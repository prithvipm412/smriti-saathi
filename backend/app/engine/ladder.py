from datetime import datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..clock import fmt, parse
from ..models import Dose, DoseStep, Checkin, CheckinStep, Alert, AlertStep, Medicine, Settings, Elder
from ..serializers import dose_dict, checkin_dict, alert_dict
from ..audit import log
from ..events import bus
from .quiet_hours import in_quiet_hours
from .alerts import create_alert
from .notify import notify_contact

# minutes after scheduled_at
REMIND_1_MIN = 0
REMIND_2_MIN = 5
ALERT_CAREGIVER_MIN = 15
SMS_FALLBACK_MIN = ALERT_CAREGIVER_MIN + 10  # 10 minutes after the caregiver alert fires
ALERT_BACKUP_MIN = 30
MISSED_MIN = 60

CHECKIN_REMIND_MIN = 0
CHECKIN_FALLBACK_MIN = 10


def _try_add_dose_step(session: Session, dose_id: int, step: str, executed_at: str) -> bool:
    session.add(DoseStep(dose_id=dose_id, step=step, executed_at=executed_at))
    try:
        session.commit()
        return True
    except IntegrityError:
        session.rollback()
        return False


def _try_add_checkin_step(session: Session, checkin_id: int, step: str, executed_at: str) -> bool:
    session.add(CheckinStep(checkin_id=checkin_id, step=step, executed_at=executed_at))
    try:
        session.commit()
        return True
    except IntegrityError:
        session.rollback()
        return False


def _address(session: Session) -> str:
    elder = session.query(Elder).first()
    return elder.address_term if elder else "the elder"


def tick_doses(session: Session, now: datetime) -> None:
    settings = session.query(Settings).first()
    active = session.query(Dose).filter(Dose.status.in_(["pending", "reminded"])).all()
    address = _address(session)

    for dose in active:
        scheduled = parse(dose.scheduled_at)
        elapsed_min = (now - scheduled).total_seconds() / 60
        if elapsed_min < 0:
            continue

        med = session.get(Medicine, dose.medicine_id)
        medicine_name = med.name if med else "Dawai"

        if elapsed_min >= REMIND_1_MIN:
            if _try_add_dose_step(session, dose.id, "remind_1", fmt(scheduled)):
                dose.status = "reminded"
                session.commit()
                bus.publish(["elder"], "reminder", {"dose_id": dose.id, "medicine_name": medicine_name, "step": "remind_1"})
                bus.publish(["caregiver", "family"], "dose_update", dose_dict(session, dose, medicine_name))
                log(session, "system", "dose.remind_1", {"dose_id": dose.id})

        if elapsed_min >= REMIND_2_MIN:
            if _try_add_dose_step(session, dose.id, "remind_2", fmt(scheduled + timedelta(minutes=REMIND_2_MIN))):
                bus.publish(["elder"], "reminder", {"dose_id": dose.id, "medicine_name": medicine_name, "step": "remind_2"})
                bus.publish(["caregiver", "family"], "dose_update", dose_dict(session, dose, medicine_name))
                log(session, "system", "dose.remind_2", {"dose_id": dose.id})

        if elapsed_min >= ALERT_CAREGIVER_MIN and not in_quiet_hours(settings, now):
            if _try_add_dose_step(session, dose.id, "alert_caregiver", fmt(scheduled + timedelta(minutes=ALERT_CAREGIVER_MIN))):
                time_str = scheduled.strftime("%H:%M")
                create_alert(
                    session, kind="missed_dose", severity="medium",
                    reason=f"{address} did not confirm the {time_str} {medicine_name} after two reminders.",
                    reason_hi=f"{address} ne {time_str} ki {medicine_name} do reminder ke baad confirm nahi ki.",
                    source_ref_type="dose", source_ref_id=dose.id, first_step="alert_caregiver",
                )
                bus.publish(["caregiver", "family"], "dose_update", dose_dict(session, dose, medicine_name))
                log(session, "system", "dose.alert_caregiver", {"dose_id": dose.id})

        alert = (
            session.query(Alert)
            .filter(Alert.source_ref_type == "dose", Alert.source_ref_id == dose.id, Alert.kind == "missed_dose")
            .order_by(Alert.id.desc())
            .first()
        )

        if alert is not None and elapsed_min >= SMS_FALLBACK_MIN and alert.status == "open" and not in_quiet_hours(settings, now):
            if _try_add_alert_step(session, alert.id, "sms_fallback", fmt(now)):
                notify_contact(session, "primary", f"Reminder: {medicine_name} still not confirmed for {address}.")
                bus.publish(["caregiver", "family"], "alert_update", alert_dict(session, alert))
                log(session, "system", "dose.sms_fallback", {"dose_id": dose.id, "alert_id": alert.id})

        if alert is not None and elapsed_min >= ALERT_BACKUP_MIN and not in_quiet_hours(settings, now):
            if _try_add_alert_step(session, alert.id, "alert_backup", fmt(scheduled + timedelta(minutes=ALERT_BACKUP_MIN))):
                notify_contact(session, "backup", f"{medicine_name} still not confirmed for {address}.")
                bus.publish(["caregiver", "family"], "alert_update", alert_dict(session, alert))
                log(session, "system", "dose.alert_backup", {"dose_id": dose.id, "alert_id": alert.id})

        if elapsed_min >= MISSED_MIN and dose.status not in ("confirmed", "declined"):
            dose.status = "missed"
            session.commit()
            bus.publish(["caregiver", "family"], "dose_update", dose_dict(session, dose, medicine_name))
            log(session, "system", "dose.missed", {"dose_id": dose.id})


def _try_add_alert_step(session: Session, alert_id: int, step: str, executed_at: str) -> bool:
    session.add(AlertStep(alert_id=alert_id, step=step, executed_at=executed_at))
    try:
        session.commit()
        return True
    except IntegrityError:
        session.rollback()
        return False


def _previous_checkin(session: Session, checkin: Checkin) -> Checkin | None:
    return (
        session.query(Checkin)
        .filter(Checkin.scheduled_at < checkin.scheduled_at)
        .order_by(Checkin.scheduled_at.desc())
        .first()
    )


def tick_checkins(session: Session, now: datetime) -> None:
    settings = session.query(Settings).first()
    active = session.query(Checkin).filter(Checkin.status == "pending").all()
    address = _address(session)

    for checkin in active:
        scheduled = parse(checkin.scheduled_at)
        elapsed_min = (now - scheduled).total_seconds() / 60
        if elapsed_min < 0:
            continue

        if elapsed_min >= CHECKIN_REMIND_MIN:
            if _try_add_checkin_step(session, checkin.id, "remind", fmt(scheduled)):
                bus.publish(["elder"], "checkin", {"checkin_id": checkin.id, "slot": checkin.slot})
                bus.publish(["caregiver", "family"], "checkin_update", checkin_dict(checkin))
                log(session, "system", "checkin.remind", {"checkin_id": checkin.id})

        if elapsed_min >= CHECKIN_FALLBACK_MIN and checkin.status == "pending" and not in_quiet_hours(settings, now):
            checkin.status = "missed"
            session.commit()
            prev = _previous_checkin(session, checkin)
            severity = "medium" if prev is not None and prev.status == "missed" else "low"
            create_alert(
                session, kind="missed_checkin", severity=severity,
                reason=f"{address} did not respond to the {checkin.slot} check-in.",
                reason_hi=f"{address} ne {checkin.slot} check-in ka jawab nahi diya.",
                source_ref_type="checkin", source_ref_id=checkin.id, first_step="alert_caregiver",
            )
            bus.publish(["caregiver", "family"], "checkin_update", checkin_dict(checkin))
            log(session, "system", "checkin.missed", {"checkin_id": checkin.id})
