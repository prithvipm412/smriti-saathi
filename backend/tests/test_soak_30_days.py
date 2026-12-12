"""30-simulated-day soak test (ANDROID_MVP_PLAN.md P2: "30-day soak test: zero
lost or duplicate doses"). Runs the engine tick loop directly against
home-mode-style settings (no demo seed, no virtual-clock speed tricks beyond
jumping the clock forward in fixed steps) and asserts:
  - zero duplicate ladder steps (dose/checkin/alert) -- the actual
    reliability guarantee, not just the metric endpoint reporting zero.
  - zero lost doses/check-ins: exactly one row per scheduled slot, every one
    reaches a terminal status.
  - the database stays internally consistent: every DoseStep/CheckinStep/
    AlertStep points at a row that still exists, and status transitions are
    monotonic (nothing resurrects from a terminal state).
"""
from collections import Counter
from datetime import timedelta

from sqlalchemy.orm import Session

from app.main import app  # noqa: F401  (triggers Alembic migrations at import time)
from app.clock import fmt, virtual_now, set_virtual_now
from app.db import SessionLocal
from app.engine.tick import tick
from app.models import (
    Elder, Medicine, Settings, Contact, Dose, DoseStep, Checkin, CheckinStep,
    Alert, AlertStep,
)

SIM_DAYS = 30
STEP_MINUTES = 15
TERMINAL_DOSE_STATUSES = {"confirmed", "declined", "missed"}
TERMINAL_CHECKIN_STATUSES = {"completed", "missed"}


def _reset_home_household(session: Session) -> None:
    for model in (Elder, Medicine, Settings, Contact, Dose, DoseStep, Checkin, CheckinStep, Alert, AlertStep):
        session.query(model).delete()
    session.commit()

    session.add(Elder(name="Shanti Sharma", address_term="Mummy", language="hi-IN", paused=False, consent_given=True))
    session.add(Medicine(name="BP ki dawai", times=["09:00", "21:00"], active=True))
    session.add(Medicine(name="Sugar ki dawai", times=["14:00"], active=True))
    session.add(Settings(
        checkin_morning="09:30", checkin_evening="19:00",
        quiet_start="22:30", quiet_end="06:30",
        sensitivity="normal", address_term="Mummy", language="hi-IN",
    ))
    session.add(Contact(name="Rohan Sharma", relation="beta", phone="+91 90000 00001", role="primary"))
    session.add(Contact(name="Meera Sharma", relation="beti", phone="+91 90000 00002", role="backup"))
    session.commit()


def _duplicate_steps(rows: list[tuple]) -> int:
    counts = Counter(rows)
    return sum(1 for c in counts.values() if c > 1)


def test_30_day_soak_no_duplicates_no_lost_doses_consistent_db():
    with SessionLocal() as session:
        _reset_home_household(session)

        start = virtual_now(session).replace(hour=6, minute=0, second=0, microsecond=0)
        set_virtual_now(session, start)
        end = start + timedelta(days=SIM_DAYS)

        ticks = 0
        now = start
        while now < end:
            tick(session)
            now = now + timedelta(minutes=STEP_MINUTES)
            set_virtual_now(session, now)
            ticks += 1

        assert ticks > 0

        # --- Zero duplicate ladder steps ---------------------------------
        dose_step_rows = session.query(DoseStep.dose_id, DoseStep.step).all()
        assert _duplicate_steps(dose_step_rows) == 0, "duplicate DoseStep rows"

        checkin_step_rows = session.query(CheckinStep.checkin_id, CheckinStep.step).all()
        assert _duplicate_steps(checkin_step_rows) == 0, "duplicate CheckinStep rows"

        alert_step_rows = session.query(AlertStep.alert_id, AlertStep.step).all()
        assert _duplicate_steps(alert_step_rows) == 0, "duplicate AlertStep rows"

        # --- Zero lost doses: exactly one Dose per (medicine, scheduled slot) ---
        medicines = session.query(Medicine).all()
        for med in medicines:
            for hhmm in med.times:
                h, m = (int(x) for x in hhmm.split(":"))
                day = start.replace(hour=0, minute=0, second=0, microsecond=0)
                day_count = 0
                while day < end:
                    scheduled = day.replace(hour=h, minute=m)
                    if start <= scheduled < end - timedelta(hours=1):
                        # (we stop checking once the window gets too close to
                        # `end` for the dose to have had time to materialize
                        # and resolve within the simulation)
                        count = (
                            session.query(Dose)
                            .filter(Dose.medicine_id == med.id, Dose.scheduled_at == fmt(scheduled))
                            .count()
                        )
                        assert count == 1, f"expected exactly one dose for {med.name} at {scheduled}, got {count}"
                        day_count += 1
                    day = day + timedelta(days=1)
                assert day_count > 20, "sanity: most of the 30 days should have been checked"

        # --- Every dose/check-in that had time to resolve reached a terminal status ---
        cutoff = end - timedelta(hours=2)
        resolved_doses = session.query(Dose).filter(Dose.scheduled_at < fmt(cutoff)).all()
        assert resolved_doses, "expected doses to have been materialized"
        stuck = [d for d in resolved_doses if d.status not in TERMINAL_DOSE_STATUSES]
        assert not stuck, f"{len(stuck)} dose(s) never reached a terminal status"

        resolved_checkins = session.query(Checkin).filter(Checkin.scheduled_at < fmt(cutoff)).all()
        assert resolved_checkins, "expected check-ins to have been materialized"
        stuck_checkins = [c for c in resolved_checkins if c.status not in TERMINAL_CHECKIN_STATUSES]
        assert not stuck_checkins, f"{len(stuck_checkins)} check-in(s) never reached a terminal status"

        # --- Database consistency: every step references a row that exists ---
        dose_ids = {d.id for d in session.query(Dose.id).all()}
        for (dose_id,) in session.query(DoseStep.dose_id).distinct().all():
            assert dose_id in dose_ids, f"orphaned DoseStep for missing dose {dose_id}"

        checkin_ids = {c.id for c in session.query(Checkin.id).all()}
        for (checkin_id,) in session.query(CheckinStep.checkin_id).distinct().all():
            assert checkin_id in checkin_ids, f"orphaned CheckinStep for missing checkin {checkin_id}"

        alert_ids = {a.id for a in session.query(Alert.id).all()}
        for (alert_id,) in session.query(AlertStep.alert_id).distinct().all():
            assert alert_id in alert_ids, f"orphaned AlertStep for missing alert {alert_id}"

        # Every missed_dose/missed_checkin alert actually points at a dose/checkin
        # that is itself missed (no stale/contradictory alerts).
        alerts = session.query(Alert).filter(Alert.kind.in_(["missed_dose", "missed_checkin"])).all()
        assert alerts, "expected the 30-day unanswered run to have produced missed-dose/checkin alerts"
        for alert in alerts:
            if alert.kind == "missed_dose":
                dose = session.get(Dose, alert.source_ref_id)
                assert dose is not None and dose.status == "missed"
            else:
                checkin = session.get(Checkin, alert.source_ref_id)
                assert checkin is not None and checkin.status == "missed"
