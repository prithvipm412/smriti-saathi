from fastapi import APIRouter, Depends
from sqlalchemy import inspect
from sqlalchemy.orm import Session

from ..db import get_session
from .. import models

router = APIRouter()

EXPORT_MODELS = [
    models.Elder, models.Contact, models.FamilyMember, models.Medicine, models.Dose,
    models.DoseStep, models.Checkin, models.CheckinStep, models.Alert, models.AlertStep,
    models.Outbox, models.Answer, models.GameSession, models.RepeatEvent,
    models.DailyMetric, models.Settings, models.Consent, models.AuditLog, models.DailySummary,
    models.ReminderVoice,
]


def _row_dict(row) -> dict:
    mapper = inspect(row).mapper
    return {col.key: getattr(row, col.key) for col in mapper.columns}


@router.get("/api/export")
def export_data(session: Session = Depends(get_session)):
    return {model.__tablename__: [_row_dict(r) for r in session.query(model).all()] for model in EXPORT_MODELS}
