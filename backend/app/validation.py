import re

_HHMM_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def validate_hhmm(value: str) -> str:
    """Validate a 24h "HH:MM" string. Used for medicine times, check-in
    times, and quiet hours — all parsed later with int(x) for x in
    value.split(':') by the scheduler, which raises and silently kills the
    background tick loop's pass for that medicine/household if it's ever
    malformed, directly undermining "a reminder is never silently lost"."""
    if not _HHMM_RE.match(value):
        raise ValueError(f"'{value}' is not a valid 24h HH:MM time")
    return value
