from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from ..clock import fmt
from ..models import Dose, DoseStep, Checkin, Alert, DailySummary
from ..events import bus
from .notify import notify_family_push

SUMMARY_HOUR = 20


def _on_time(session: Session, dose: Dose) -> bool:
    if dose.status != "confirmed":
        return False
    remind_1 = (
        session.query(DoseStep).filter(DoseStep.dose_id == dose.id, DoseStep.step == "remind_1").first()
    )
    remind_2 = (
        session.query(DoseStep).filter(DoseStep.dose_id == dose.id, DoseStep.step == "remind_2").first()
    )
    # "on time" = confirmed before the second (5-minute) reminder fired, or no
    # second reminder was needed at all.
    return remind_2 is None


def _build_text(doses_on_time: int, doses_total: int, checkins_done: int, checkins_total: int, open_alerts: int) -> tuple[str, str]:
    if open_alerts > 0:
        en = f"Today: {doses_on_time} of {doses_total} medicines on time, {checkins_done} of {checkins_total} check-ins done. {open_alerts} alert(s) need attention."
        hi = f"Aaj: {doses_total} mein se {doses_on_time} dawaiyan time par, {checkins_total} mein se {checkins_done} check-in hue. {open_alerts} alert par dhyaan dein."
    else:
        en = f"Today: {doses_on_time} of {doses_total} medicines on time, {checkins_done} of {checkins_total} check-ins done. No alerts."
        hi = f"Aaj: {doses_total} mein se {doses_on_time} dawaiyan time par, {checkins_total} mein se {checkins_done} check-in hue. Koi alert nahi."
    return en, hi


def generate_summary(session: Session, now: datetime) -> DailySummary:
    date_str = now.date().isoformat()
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    day_end = day_start + timedelta(days=1)

    doses = (
        session.query(Dose)
        .filter(Dose.scheduled_at >= fmt(day_start), Dose.scheduled_at < fmt(day_end))
        .all()
    )
    checkins = (
        session.query(Checkin)
        .filter(Checkin.scheduled_at >= fmt(day_start), Checkin.scheduled_at < fmt(day_end))
        .all()
    )
    open_alerts = (
        session.query(Alert)
        .filter(Alert.created_at >= fmt(day_start), Alert.created_at < fmt(day_end), Alert.status != "handled")
        .count()
    )

    doses_total = len(doses)
    doses_on_time = sum(1 for d in doses if _on_time(session, d))
    checkins_total = len(checkins)
    checkins_done = sum(1 for c in checkins if c.status == "completed")

    text_en, text_hi = _build_text(doses_on_time, doses_total, checkins_done, checkins_total, open_alerts)

    row = session.query(DailySummary).filter(DailySummary.date == date_str).first()
    if row is None:
        row = DailySummary(date=date_str)
        session.add(row)
    row.generated_at = fmt(now)
    row.text_en = text_en
    row.text_hi = text_hi
    row.doses_on_time = doses_on_time
    row.doses_total = doses_total
    row.checkins_done = checkins_done
    row.checkins_total = checkins_total
    row.open_alerts = open_alerts
    session.commit()
    return row


def maybe_generate_daily_summary(session: Session, now: datetime) -> None:
    if now.hour < SUMMARY_HOUR:
        return
    date_str = now.date().isoformat()
    existing = session.query(DailySummary).filter(DailySummary.date == date_str).first()
    if existing is not None:
        return
    generate_summary(session, now)
    bus.publish(["caregiver", "family"], "daily_summary", {})
    notify_family_push(session, title="Daily summary ready", body="Today's family summary is ready.")
