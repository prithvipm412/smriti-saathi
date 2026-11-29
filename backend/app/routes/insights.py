from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db import get_session
from ..insights.change import compute_change

router = APIRouter()


@router.get("/api/insights/change")
def get_insights_change(session: Session = Depends(get_session)):
    return compute_change(session)
