from sqlalchemy import (
    Column, Integer, String, Boolean, Float, Text, JSON, UniqueConstraint, ForeignKey
)
from .db import Base


class Elder(Base):
    __tablename__ = "elder"
    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    address_term = Column(String, nullable=False, default="Mummy")
    language = Column(String, nullable=False, default="hi-IN")
    photo_url = Column(String, nullable=True)
    paused = Column(Boolean, nullable=False, default=False)
    consent_given = Column(Boolean, nullable=False, default=False)


class Contact(Base):
    __tablename__ = "contacts"
    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    relation = Column(String, nullable=False)
    phone = Column(String, nullable=False)
    role = Column(String, nullable=False)  # primary | backup


class FamilyMember(Base):
    __tablename__ = "family_members"
    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    relation = Column(String, nullable=False)
    aliases = Column(JSON, nullable=False, default=list)
    photo_path = Column(String, nullable=True)


class Medicine(Base):
    __tablename__ = "medicines"
    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    times = Column(JSON, nullable=False, default=list)  # ["09:00", "21:00"]
    active = Column(Boolean, nullable=False, default=True)


class Dose(Base):
    __tablename__ = "doses"
    __table_args__ = (UniqueConstraint("medicine_id", "scheduled_at", name="uq_dose_medicine_time"),)
    id = Column(Integer, primary_key=True)
    medicine_id = Column(Integer, ForeignKey("medicines.id"), nullable=False)
    scheduled_at = Column(String, nullable=False)
    status = Column(String, nullable=False, default="pending")


class DoseStep(Base):
    __tablename__ = "dose_steps"
    __table_args__ = (UniqueConstraint("dose_id", "step", name="uq_dose_step"),)
    id = Column(Integer, primary_key=True)
    dose_id = Column(Integer, ForeignKey("doses.id"), nullable=False)
    step = Column(String, nullable=False)
    executed_at = Column(String, nullable=False)


class Checkin(Base):
    __tablename__ = "checkins"
    __table_args__ = (UniqueConstraint("slot", "scheduled_at", name="uq_checkin_slot_time"),)
    id = Column(Integer, primary_key=True)
    slot = Column(String, nullable=False)  # morning | evening
    scheduled_at = Column(String, nullable=False)
    status = Column(String, nullable=False, default="pending")
    ate = Column(String, nullable=True)
    mood = Column(String, nullable=True)
    needs_help = Column(String, nullable=True)


class CheckinStep(Base):
    __tablename__ = "checkin_steps"
    __table_args__ = (UniqueConstraint("checkin_id", "step", name="uq_checkin_step"),)
    id = Column(Integer, primary_key=True)
    checkin_id = Column(Integer, ForeignKey("checkins.id"), nullable=False)
    step = Column(String, nullable=False)
    executed_at = Column(String, nullable=False)


class Alert(Base):
    __tablename__ = "alerts"
    id = Column(Integer, primary_key=True)
    kind = Column(String, nullable=False)
    severity = Column(String, nullable=False)
    reason = Column(String, nullable=False)
    reason_hi = Column(String, nullable=False)
    status = Column(String, nullable=False, default="open")
    created_at = Column(String, nullable=False)
    ack_at = Column(String, nullable=True)
    handled_at = Column(String, nullable=True)
    source_ref_type = Column(String, nullable=True)
    source_ref_id = Column(Integer, nullable=True)
    latency_ms = Column(Integer, nullable=True)
    # Only for kind="distress": voice | button | fall | other. Null otherwise
    # (and for distress alerts created before this column existed).
    distress_source = Column(String, nullable=True)


class AlertStep(Base):
    __tablename__ = "alert_steps"
    __table_args__ = (UniqueConstraint("alert_id", "step", name="uq_alert_step"),)
    id = Column(Integer, primary_key=True)
    alert_id = Column(Integer, ForeignKey("alerts.id"), nullable=False)
    step = Column(String, nullable=False)
    executed_at = Column(String, nullable=False)


class Outbox(Base):
    __tablename__ = "outbox"
    id = Column(Integer, primary_key=True)
    channel = Column(String, nullable=False)
    recipient = Column(String, nullable=False)
    body = Column(String, nullable=False)
    status = Column(String, nullable=False, default="simulated")
    created_at = Column(String, nullable=False)


class Answer(Base):
    __tablename__ = "answers"
    id = Column(Integer, primary_key=True)
    idempotency_key = Column(String, nullable=False, unique=True)
    prompt = Column(String, nullable=False)
    ref_id = Column(Integer, nullable=True)
    state = Column(String, nullable=False)
    value = Column(String, nullable=True)
    transcript = Column(String, nullable=True)
    latency_ms = Column(Integer, nullable=True)
    answered_at = Column(String, nullable=False)


class GameSession(Base):
    __tablename__ = "game_sessions"
    id = Column(Integer, primary_key=True)
    type = Column(String, nullable=False)
    level = Column(Integer, nullable=False, default=3)
    words = Column(JSON, nullable=True)
    family_id = Column(Integer, nullable=True)
    sequence = Column(JSON, nullable=True)
    created_at = Column(String, nullable=False)
    completed = Column(Boolean, nullable=False, default=False)
    correct = Column(Integer, nullable=True)
    total = Column(Integer, nullable=True)
    score = Column(Float, nullable=True)


class RepeatEvent(Base):
    __tablename__ = "repeat_events"
    id = Column(Integer, primary_key=True)
    kind = Column(String, nullable=False)  # day | time | family
    occurred_at = Column(String, nullable=False)


class VoiceMessage(Base):
    __tablename__ = "voice_messages"
    id = Column(Integer, primary_key=True)
    from_name = Column(String, nullable=False)
    created_at = Column(String, nullable=False)
    duration_s = Column(Integer, nullable=False, default=0)
    played = Column(Boolean, nullable=False, default=False)
    audio_path = Column(String, nullable=False)


class DailyMetric(Base):
    __tablename__ = "daily_metrics"
    id = Column(Integer, primary_key=True)
    date = Column(String, nullable=False, unique=True)
    checkin_completion = Column(Float, nullable=False, default=0)
    dose_adherence = Column(Float, nullable=False, default=0)
    unclear_rate = Column(Float, nullable=False, default=0)
    repeat_count = Column(Integer, nullable=False, default=0)
    game_score = Column(Float, nullable=True)
    median_latency_ms = Column(Integer, nullable=True)


class Settings(Base):
    __tablename__ = "settings"
    id = Column(Integer, primary_key=True)
    checkin_morning = Column(String, nullable=False, default="09:30")
    checkin_evening = Column(String, nullable=False, default="19:00")
    quiet_start = Column(String, nullable=False, default="22:30")
    quiet_end = Column(String, nullable=False, default="06:30")
    sensitivity = Column(String, nullable=False, default="normal")
    address_term = Column(String, nullable=False, default="Mummy")
    language = Column(String, nullable=False, default="hi-IN")


class ClockState(Base):
    __tablename__ = "clock"
    id = Column(Integer, primary_key=True)
    speed = Column(Integer, nullable=False, default=1)
    anchor_real = Column(String, nullable=False)
    anchor_virtual = Column(String, nullable=False)
    simulate_no_response = Column(Boolean, nullable=False, default=False)


class Consent(Base):
    __tablename__ = "consents"
    id = Column(Integer, primary_key=True)
    given = Column(Boolean, nullable=False)
    method = Column(String, nullable=False)
    at = Column(String, nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_log"
    id = Column(Integer, primary_key=True)
    at = Column(String, nullable=False)
    actor = Column(String, nullable=False)  # system | elder | caregiver
    action = Column(String, nullable=False)
    details = Column(JSON, nullable=True)


class Caregiver(Base):
    __tablename__ = "caregivers"
    id = Column(Integer, primary_key=True)
    email = Column(String, nullable=False, unique=True)
    name = Column(String, nullable=False)
    password_hash = Column(String, nullable=False)
    created_at = Column(String, nullable=False)


class CaregiverToken(Base):
    __tablename__ = "caregiver_tokens"
    id = Column(Integer, primary_key=True)
    token = Column(String, nullable=False, unique=True)
    caregiver_id = Column(Integer, ForeignKey("caregivers.id"), nullable=False)
    created_at = Column(String, nullable=False)
    revoked = Column(Boolean, nullable=False, default=False)


class PairingCode(Base):
    __tablename__ = "pairing_codes"
    id = Column(Integer, primary_key=True)
    code = Column(String, nullable=False, unique=True)
    created_at = Column(String, nullable=False)
    expires_at = Column(String, nullable=False)
    claimed = Column(Boolean, nullable=False, default=False)


class Device(Base):
    __tablename__ = "devices"
    id = Column(Integer, primary_key=True)
    token = Column(String, nullable=False, unique=True)
    role = Column(String, nullable=False)  # elder | family
    device_name = Column(String, nullable=False)
    paired_at = Column(String, nullable=False)
    revoked = Column(Boolean, nullable=False, default=False)
    # Which elder this device belongs to. Nullable for devices paired before
    # this column existed; app.reminder_voices.device_elder_id() falls back
    # to the household's (only) elder for those.
    elder_id = Column(Integer, ForeignKey("elder.id"), nullable=True)


class PushToken(Base):
    __tablename__ = "push_tokens"
    id = Column(Integer, primary_key=True)
    device_id = Column(Integer, ForeignKey("devices.id"), nullable=False)
    fcm_token = Column(String, nullable=False)
    created_at = Column(String, nullable=False)


class ScheduleState(Base):
    __tablename__ = "schedule_state"
    id = Column(Integer, primary_key=True)
    version = Column(Integer, nullable=False, default=1)


class DailySummary(Base):
    __tablename__ = "daily_summaries"
    id = Column(Integer, primary_key=True)
    date = Column(String, nullable=False, unique=True)
    generated_at = Column(String, nullable=False)
    text_en = Column(String, nullable=False)
    text_hi = Column(String, nullable=False)
    doses_on_time = Column(Integer, nullable=False, default=0)
    doses_total = Column(Integer, nullable=False, default=0)
    checkins_done = Column(Integer, nullable=False, default=0)
    checkins_total = Column(Integer, nullable=False, default=0)
    open_alerts = Column(Integer, nullable=False, default=0)


class ReminderVoice(Base):
    """One family-recorded clip per elder per reminder slot. `slot` is
    "medicine" (generic), "medicine:<medicine_id>", "checkin_morning" or
    "checkin_evening" — a single string so the unique constraint works
    (SQLite treats NULL medicine_ids as distinct in a composite UNIQUE)."""
    __tablename__ = "reminder_voices"
    __table_args__ = (UniqueConstraint("elder_id", "slot", name="uq_reminder_voice_slot"),)
    id = Column(Integer, primary_key=True)
    elder_id = Column(Integer, ForeignKey("elder.id"), nullable=False)
    slot = Column(String, nullable=False)
    kind = Column(String, nullable=False)  # medicine | checkin_morning | checkin_evening
    medicine_id = Column(Integer, nullable=True)
    filename = Column(String, nullable=False)  # basename under DATA_DIR/reminder_voices/elder_<id>/
    content_type = Column(String, nullable=False)
    size_bytes = Column(Integer, nullable=False)
    duration_ms = Column(Integer, nullable=False)
    sha256 = Column(String, nullable=False)
    created_at = Column(String, nullable=False)
    updated_at = Column(String, nullable=False)
