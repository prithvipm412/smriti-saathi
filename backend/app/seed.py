import random
from datetime import timedelta

from sqlalchemy.orm import Session

from .auth import hash_password
from .avatars import generate_svg_avatar
from .clock import fmt, virtual_now, set_virtual_now
from .config import PHOTOS_DIR
from .models import (
    Elder, Contact, FamilyMember, Medicine, Dose, DoseStep, Checkin,
    Alert, AlertStep, RepeatEvent, GameSession, DailyMetric, Settings,
    AuditLog, Outbox, Answer, VoiceMessage, Consent,
    Caregiver, CaregiverToken, Device, PairingCode, PushToken, ScheduleState, DailySummary,
    ReminderVoice,
)
from .reminder_voices import wipe_all_files as wipe_reminder_voice_files

ALL_MODELS = [
    ReminderVoice, Elder, Contact, FamilyMember, Medicine, Dose, DoseStep, Checkin,
    Alert, AlertStep, RepeatEvent, GameSession, DailyMetric, Settings,
    AuditLog, Outbox, Answer, VoiceMessage, Consent,
    Caregiver, CaregiverToken, Device, PairingCode, PushToken, ScheduleState, DailySummary,
]

# Fixed demo-mode credentials so Codex / the Android app can hit the mobile
# endpoints (schedule, push, summary) without doing a real pairing flow first.
# Only ever seeded in APP_MODE=demo — home mode always starts with none of this.
DEMO_CAREGIVER_EMAIL = "demo@smritisaathi.app"
DEMO_CAREGIVER_PASSWORD = "demo12345"
DEMO_ELDER_DEVICE_TOKEN = "dt_demo_elder"
DEMO_FAMILY_DEVICE_TOKEN = "dt_demo_family"


def wipe(session: Session) -> None:
    for model in ALL_MODELS:
        session.query(model).delete()
    session.commit()
    # Bulk query.delete() skips ORM events, so the elder -> recordings
    # cascade in app.reminder_voices doesn't fire here; remove files directly.
    wipe_reminder_voice_files()


def _at(base_date, hhmm: str, ist):
    h, m = [int(x) for x in hhmm.split(":")]
    return base_date.replace(hour=h, minute=m, second=0, microsecond=0, tzinfo=ist)


def seed(session: Session) -> None:
    wipe(session)
    rng = random.Random(42)

    now = virtual_now(session)
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    ist = now.tzinfo
    set_virtual_now(session, now)

    elder = Elder(
        name="Shanti Sharma",
        address_term="Mummy",
        language="hi-IN",
        photo_url=None,
        paused=False,
        consent_given=True,
    )
    session.add(elder)

    session.add_all([
        Contact(name="Rohan Sharma", relation="beta", phone="+91 90000 00001", role="primary"),
        Contact(name="Meera Sharma", relation="beti", phone="+91 90000 00002", role="backup"),
    ])

    family_specs = [
        ("Rohan", "beta", ["rohan", "beta", "बेटा", "रोहन"]),
        ("Meera", "beti", ["meera", "beti", "बेटी", "मीरा"]),
        ("Arjun", "pota", ["arjun", "pota", "पोता", "अर्जुन"]),
    ]
    family_members = []
    for idx, (name, relation, aliases) in enumerate(family_specs):
        svg = generate_svg_avatar(name, idx)
        path = PHOTOS_DIR / f"family_{idx + 1}.svg"
        path.write_text(svg)
        fm = FamilyMember(name=name, relation=relation, aliases=aliases, photo_path=str(path))
        family_members.append(fm)
    session.add_all(family_members)

    bp = Medicine(name="BP ki dawai", times=["09:00", "21:00"], active=True)
    sugar = Medicine(name="Sugar ki dawai", times=["14:00"], active=True)
    session.add_all([bp, sugar])

    session.add(Settings(
        checkin_morning="09:30", checkin_evening="19:00",
        quiet_start="22:30", quiet_end="06:30",
        sensitivity="normal", address_term="Mummy", language="hi-IN",
    ))

    session.flush()  # assign ids

    medicines = [bp, sugar]

    def make_dose(medicine, day, hhmm, status, steps):
        scheduled = _at(day, hhmm, ist)
        dose = Dose(medicine_id=medicine.id, scheduled_at=fmt(scheduled), status=status)
        session.add(dose)
        session.flush()
        for step, offset_min in steps:
            session.add(DoseStep(dose_id=dose.id, step=step, executed_at=fmt(scheduled + timedelta(minutes=offset_min))))
        return dose

    def make_checkin(day, slot, hhmm, status, ate, mood, needs_help):
        scheduled = _at(day, hhmm, ist)
        session.add(Checkin(
            slot=slot, scheduled_at=fmt(scheduled), status=status,
            ate=ate, mood=mood, needs_help=needs_help,
        ))

    # Today: seed whatever would already have happened by "now" so the
    # Today tab is never empty right after a reset-and-reseed.
    for med in medicines:
        for hhmm in med.times:
            scheduled = _at(today, hhmm, ist)
            if scheduled <= now:
                elapsed_min = (now - scheduled).total_seconds() / 60
                offset = min(4, max(0, int(elapsed_min)))
                make_dose(med, today, hhmm, "confirmed", [("remind_1", 0), ("confirmed", offset)])
    if now >= _at(today, "09:30", ist):
        make_checkin(today, "morning", "09:30", "completed", "yes", "good", "no")

    # Days -14 .. -3: stable routine
    for d in range(14, 2, -1):
        day = today - timedelta(days=d)
        total_doses = 0
        confirmed_doses = 0
        for med in medicines:
            for hhmm in med.times:
                total_doses += 1
                confirmed = rng.random() < 0.95
                if confirmed:
                    confirmed_doses += 1
                    make_dose(med, day, hhmm, "confirmed", [("remind_1", 0), ("confirmed", rng.randint(1, 4))])
                else:
                    make_dose(med, day, hhmm, "missed", [("remind_1", 0), ("remind_2", 5), ("alert_caregiver", 15)])
        make_checkin(day, "morning", "09:30", "completed", "yes", "good", "no")
        make_checkin(day, "evening", "19:00", "completed", "yes", "good", "no")
        n_repeats = rng.choice([0, 0, 1])
        for _ in range(n_repeats):
            session.add(RepeatEvent(kind=rng.choice(["day", "time"]), occurred_at=fmt(_at(day, "11:00", ist))))
        game_score = round(rng.uniform(0.7, 0.9), 2)
        session.add(GameSession(
            type="words", level=3, words=["chai", "ghadi", "kitaab"], created_at=fmt(_at(day, "19:10", ist)),
            completed=True, correct=round(game_score * 3), total=3, score=game_score,
        ))
        session.add(DailyMetric(
            date=day.date().isoformat(), checkin_completion=1.0,
            dose_adherence=round(confirmed_doses / total_doses, 2),
            unclear_rate=round(rng.uniform(0.02, 0.08), 2), repeat_count=n_repeats, game_score=game_score,
            median_latency_ms=rng.randint(1800, 2500),
        ))

    # Day -2: one missed BP evening dose with full escalation ladder, acknowledged
    day_m2 = today - timedelta(days=2)
    make_dose(bp, day_m2, "09:00", "confirmed", [("remind_1", 0), ("confirmed", 2)])
    missed_dose = make_dose(bp, day_m2, "21:00", "missed", [
        ("remind_1", 0), ("remind_2", 5), ("alert_caregiver", 15),
    ])
    make_dose(sugar, day_m2, "14:00", "confirmed", [("remind_1", 0), ("confirmed", 1)])
    make_checkin(day_m2, "morning", "09:30", "completed", "yes", "good", "no")
    make_checkin(day_m2, "evening", "19:00", "completed", "yes", "okay", "no")
    alert_created = _at(day_m2, "21:15", ist)
    alert_ack = _at(day_m2, "21:20", ist)
    missed_alert = Alert(
        kind="missed_dose", severity="medium",
        reason="Mummy did not confirm the 9:00 PM BP medicine after two reminders.",
        reason_hi="Mummy ne raat 9 baje ki BP ki dawai do reminder ke baad confirm nahi ki.",
        status="acknowledged", created_at=fmt(alert_created), ack_at=fmt(alert_ack), handled_at=None,
        source_ref_type="dose", source_ref_id=missed_dose.id,
    )
    session.add(missed_alert)
    session.flush()
    session.add_all([
        AlertStep(alert_id=missed_alert.id, step="alert_caregiver", executed_at=fmt(alert_created)),
        AlertStep(alert_id=missed_alert.id, step="acknowledged", executed_at=fmt(alert_ack)),
    ])
    session.add(DailyMetric(
        date=day_m2.date().isoformat(), checkin_completion=1.0, dose_adherence=0.67,
        unclear_rate=0.05, repeat_count=1, game_score=0.75, median_latency_ms=2300,
    ))

    # Day -1: one missed check-in, 4-5 repeated questions, game score ~0.5, longer latency
    day_m1 = today - timedelta(days=1)
    for med in medicines:
        for hhmm in med.times:
            make_dose(med, day_m1, hhmm, "confirmed", [("remind_1", 0), ("confirmed", 3)])
    make_checkin(day_m1, "morning", "09:30", "completed", "yes", "okay", "no")
    missed_checkin_time = _at(day_m1, "19:00", ist)
    session.add(Checkin(slot="evening", scheduled_at=fmt(missed_checkin_time), status="missed",
                         ate=None, mood=None, needs_help=None))
    n_repeats = 5
    for i in range(n_repeats):
        session.add(RepeatEvent(
            kind=rng.choice(["day", "time", "family"]),
            occurred_at=fmt(_at(day_m1, "11:00", ist) + timedelta(hours=i)),
        ))
    session.add(GameSession(
        type="words", level=3, words=["chai", "ghadi", "kitaab"], created_at=fmt(_at(day_m1, "19:10", ist)),
        completed=True, correct=1, total=3, score=0.5,
    ))
    session.add(DailyMetric(
        date=day_m1.date().isoformat(), checkin_completion=0.5, dose_adherence=1.0,
        unclear_rate=0.22, repeat_count=n_repeats, game_score=0.5, median_latency_ms=4100,
    ))

    # A past distress alert that was a false alarm, marked handled
    distress_created = _at(today - timedelta(days=5), "16:40", ist)
    distress_handled = distress_created + timedelta(minutes=4)
    distress_alert = Alert(
        kind="distress", severity="critical",
        reason='Mummy said "dard ho raha hai" during a check-in. Turned out to be a false alarm.',
        reason_hi='Check-in ke dauraan Mummy ne "dard ho raha hai" kaha. Baad mein pata chala ki false alarm tha.',
        status="handled", created_at=fmt(distress_created), ack_at=fmt(distress_created + timedelta(minutes=1)),
        handled_at=fmt(distress_handled), source_ref_type="utterance", source_ref_id=None,
    )
    session.add(distress_alert)
    session.flush()
    session.add_all([
        AlertStep(alert_id=distress_alert.id, step="distress_detected", executed_at=fmt(distress_created)),
        AlertStep(alert_id=distress_alert.id, step="acknowledged", executed_at=fmt(distress_created + timedelta(minutes=1))),
        AlertStep(alert_id=distress_alert.id, step="handled", executed_at=fmt(distress_handled)),
    ])

    session.add(Caregiver(
        email=DEMO_CAREGIVER_EMAIL, name="Demo Caregiver",
        password_hash=hash_password(DEMO_CAREGIVER_PASSWORD), created_at=fmt(now),
    ))
    session.add(Device(token=DEMO_ELDER_DEVICE_TOKEN, role="elder", device_name="Demo elder phone", paired_at=fmt(now), revoked=False, elder_id=elder.id))
    session.add(Device(token=DEMO_FAMILY_DEVICE_TOKEN, role="family", device_name="Demo family phone", paired_at=fmt(now), revoked=False, elder_id=elder.id))
    session.add(ScheduleState(version=1))

    session.commit()


def seed_if_empty(session: Session) -> None:
    if session.query(Elder).first() is None:
        seed(session)
