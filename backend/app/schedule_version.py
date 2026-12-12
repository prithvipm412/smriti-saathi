from sqlalchemy.orm import Session

from .events import bus
from .models import ScheduleState


def get_schedule_version(session: Session) -> int:
    state = session.query(ScheduleState).first()
    if state is None:
        state = ScheduleState(version=1)
        session.add(state)
        session.commit()
    return state.version


def bump_schedule_version(session: Session) -> int:
    state = session.query(ScheduleState).first()
    if state is None:
        state = ScheduleState(version=1)
        session.add(state)
    else:
        state.version += 1
    session.commit()
    bus.publish(["elder", "caregiver", "family"], "schedule_changed", {"schedule_version": state.version})
    return state.version
