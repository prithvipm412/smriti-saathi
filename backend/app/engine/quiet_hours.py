from datetime import datetime

from ..models import Settings


def in_quiet_hours(settings: Settings, now: datetime) -> bool:
    if settings is None:
        return False
    sh, sm = (int(x) for x in settings.quiet_start.split(":"))
    eh, em = (int(x) for x in settings.quiet_end.split(":"))
    start = now.replace(hour=sh, minute=sm, second=0, microsecond=0)
    end = now.replace(hour=eh, minute=em, second=0, microsecond=0)
    if start <= end:
        return start <= now < end
    return now >= start or now < end
