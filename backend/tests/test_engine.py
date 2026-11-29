from datetime import timedelta

from app.db import SessionLocal, Base, engine
from app.clock import virtual_now, set_virtual_now, fmt
from app.models import (
    Medicine, Dose, DoseStep, Settings, Checkin, CheckinStep, Contact, Elder,
    Alert, AlertStep, Outbox,
)
from app.engine.tick import tick
from app.engine.ladder import tick_doses

# Only the tables this module's engine tests actually touch -- unlike
# app.seed.wipe(), this must NOT clear FamilyMember/VoiceMessage/etc.,
# since other test modules share the same on-disk test database within
# a single pytest run.
ENGINE_TEST_MODELS = [
    DoseStep, Dose, CheckinStep, Checkin, AlertStep, Alert, Outbox, Contact, Settings, Medicine,
]


def fresh_session():
    Base.metadata.create_all(bind=engine)
    session = SessionLocal()
    for model in ENGINE_TEST_MODELS:
        session.query(model).delete()
    session.commit()
    if session.query(Elder).first() is None:
        session.add(Elder(name="Shanti Sharma", address_term="Mummy", language="hi-IN", paused=False, consent_given=True))
    session.add(Contact(name="Rohan Sharma", relation="beta", phone="+91 90000 00001", role="primary"))
    session.add(Contact(name="Meera Sharma", relation="beti", phone="+91 90000 00002", role="backup"))
    session.add(Settings(
        checkin_morning="09:30", checkin_evening="19:00",
        quiet_start="22:30", quiet_end="06:30",
        sensitivity="normal", address_term="Mummy", language="hi-IN",
    ))
    med = Medicine(name="BP ki dawai", times=["09:00", "21:00"], active=True)
    session.add(med)
    session.commit()
    return session, med


def set_now(session, dt):
    set_virtual_now(session, dt)


def test_tick_twice_creates_each_step_exactly_once():
    session, med = fresh_session()
    now = virtual_now(session).replace(hour=9, minute=0, second=0, microsecond=0)
    set_now(session, now)

    dose = Dose(medicine_id=med.id, scheduled_at=fmt(now), status="pending")
    session.add(dose)
    session.commit()

    set_now(session, now + timedelta(minutes=20))
    tick_doses(session, now + timedelta(minutes=20))
    tick_doses(session, now + timedelta(minutes=20))  # run twice at the same virtual time

    steps = session.query(DoseStep).filter(DoseStep.dose_id == dose.id).all()
    step_names = sorted(s.step for s in steps)
    assert step_names == ["alert_caregiver", "remind_1", "remind_2"]

    alerts = session.query(Alert).filter(Alert.source_ref_type == "dose", Alert.source_ref_id == dose.id).all()
    assert len(alerts) == 1


def test_restart_creates_no_duplicates():
    session, med = fresh_session()
    now = virtual_now(session).replace(hour=9, minute=0, second=0, microsecond=0)
    set_now(session, now)
    dose = Dose(medicine_id=med.id, scheduled_at=fmt(now), status="pending")
    session.add(dose)
    session.commit()

    later = now + timedelta(minutes=16)
    tick_doses(session, later)
    session.close()  # simulate restart: fresh session/connection

    session2 = SessionLocal()
    tick_doses(session2, later)

    steps = session2.query(DoseStep).filter(DoseStep.dose_id == dose.id).all()
    step_names = sorted(s.step for s in steps)
    assert step_names == ["alert_caregiver", "remind_1", "remind_2"]


def test_confirmation_stops_the_ladder():
    session, med = fresh_session()
    now = virtual_now(session).replace(hour=9, minute=0, second=0, microsecond=0)
    set_now(session, now)
    dose = Dose(medicine_id=med.id, scheduled_at=fmt(now), status="pending")
    session.add(dose)
    session.commit()

    tick_doses(session, now)  # remind_1 fires
    dose.status = "confirmed"
    session.commit()

    # Jump far past every later ladder step; because status is no longer
    # pending/reminded, tick_doses must not touch it again.
    tick_doses(session, now + timedelta(minutes=90))

    session.refresh(dose)
    assert dose.status == "confirmed"
    steps = session.query(DoseStep).filter(DoseStep.dose_id == dose.id).all()
    assert [s.step for s in steps] == ["remind_1"]


def test_quiet_hours_queue_non_critical_alerts():
    session, med = fresh_session()
    now = virtual_now(session).replace(hour=23, minute=0, second=0, microsecond=0)  # inside 22:30-06:30 quiet hours
    set_now(session, now)
    dose = Dose(medicine_id=med.id, scheduled_at=fmt(now), status="pending")
    session.add(dose)
    session.commit()

    later = now + timedelta(minutes=20)  # past the alert_caregiver offset
    tick_doses(session, later)

    alerts = session.query(Alert).filter(Alert.source_ref_type == "dose", Alert.source_ref_id == dose.id).all()
    assert len(alerts) == 0  # queued, not delivered during quiet hours
    steps = session.query(DoseStep).filter(DoseStep.dose_id == dose.id).all()
    assert "alert_caregiver" not in [s.step for s in steps]

    # once quiet hours end (next morning), the queued alert is delivered
    after_quiet_hours = (now + timedelta(days=1)).replace(hour=7, minute=0, second=0, microsecond=0)
    tick_doses(session, after_quiet_hours)
    alerts = session.query(Alert).filter(Alert.source_ref_type == "dose", Alert.source_ref_id == dose.id).all()
    assert len(alerts) == 1


def test_distress_bypasses_quiet_hours():
    from app.engine.alerts import create_distress_alert

    session, med = fresh_session()
    now = virtual_now(session).replace(hour=23, minute=30, second=0, microsecond=0)
    set_now(session, now)

    alert = create_distress_alert(session, "madad karo")
    assert alert.severity == "critical"
    assert alert.status == "open"


def test_sms_fallback_goes_to_outbox_when_twilio_unset():
    session, med = fresh_session()
    now = virtual_now(session).replace(hour=9, minute=0, second=0, microsecond=0)
    set_now(session, now)
    dose = Dose(medicine_id=med.id, scheduled_at=fmt(now), status="pending")
    session.add(dose)
    session.commit()

    tick_doses(session, now + timedelta(minutes=26))  # past alert_caregiver (15) + sms_fallback (25)

    outbox = session.query(Outbox).all()
    assert len(outbox) >= 1
    assert all(o.status == "simulated" for o in outbox)
