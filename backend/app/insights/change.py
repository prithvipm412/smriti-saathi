import statistics

from sqlalchemy.orm import Session

from ..models import DailyMetric, Elder
from .baseline import compute_baseline, recent_metrics, days_of_baseline_data, MIN_BASELINE_DAYS

# For each metric: whether an INCREASE is the concerning direction, and the
# minimum absolute change (in the metric's own units) required before a
# statistically significant deviation is even considered worth flagging.
# (section 8: "minimum absolute deltas so tiny baselines don't over-trigger")
METRIC_RULES = {
    "checkin_completion": {"bad_direction": "decrease", "min_delta": 0.25},
    "dose_adherence": {"bad_direction": "decrease", "min_delta": 0.20},
    "unclear_rate": {"bad_direction": "increase", "min_delta": 0.0},
    "repeat_count": {"bad_direction": "increase", "min_delta": 3},
    "game_score": {"bad_direction": "decrease", "min_delta": 0.2},
    "median_latency_ms": {"bad_direction": "increase", "min_delta": 0.0},
}


def _sentence_for(field: str, mean_last3: float, baseline_mean: float) -> tuple[str, str]:
    if field == "checkin_completion":
        missed = max(0, round((1 - mean_last3) * 3))
        usual = max(0, round((1 - baseline_mean) * 3))
        return (
            f"Missed {missed} check-ins in the last 3 days (usually {usual}).",
            f"Pichhle 3 dinon mein {missed} check-in miss hue (aam taur par {usual}).",
        )
    if field == "dose_adherence":
        return (
            "Missed or declined more medicine doses than usual in the last 3 days.",
            "Pichhle 3 dinon mein aam se zyada dawai ki doses miss ya decline hui.",
        )
    if field == "repeat_count":
        return (
            f"Repeated questions about {round(mean_last3)} times a day (usually about {round(baseline_mean)}).",
            f"Din mein lagbhag {round(mean_last3)} baar sawaal dohraaye (aam taur par {round(baseline_mean)}).",
        )
    if field == "game_score":
        return (
            "Memory game scores were lower than usual in the last 3 days.",
            "Pichhle 3 dinon mein memory game ke score aam se kam rahe.",
        )
    if field == "unclear_rate":
        return (
            "More answers were unclear than usual in the last 3 days.",
            "Pichhle 3 dinon mein aam se zyada jawab samajh nahi aaye.",
        )
    if field == "median_latency_ms":
        return (
            "It took longer than usual to respond to prompts in the last 3 days.",
            "Pichhle 3 dinon mein jawab dene mein aam se zyada samay laga.",
        )
    return ("", "")


def compute_change(session: Session) -> dict:
    total_days = session.query(DailyMetric).count()
    baseline = compute_baseline(session)
    have = days_of_baseline_data(session)

    if baseline is None:
        return {
            "status": "learning",
            "days_of_data": total_days,
            "learning_progress": {"have": have, "need": MIN_BASELINE_DAYS},
            "card": None,
        }

    rows = recent_metrics(session, limit=17)
    last3 = rows[-3:] if len(rows) >= 3 else rows

    flagged_gt2 = []
    flagged_gt3 = []
    for field, rule in METRIC_RULES.items():
        b = baseline.get(field)
        if not b:
            continue
        vals = [getattr(r, field) for r in last3 if getattr(r, field) is not None]
        if not vals:
            continue
        mean_last3 = statistics.fmean(vals)
        std = b["std"] if b["std"] > 0 else 0.0001
        if rule["bad_direction"] == "decrease":
            delta = b["mean"] - mean_last3
        else:
            delta = mean_last3 - b["mean"]
        z = delta / std
        if delta < rule["min_delta"]:
            continue
        if z > 2:
            flagged_gt2.append((field, mean_last3, b["mean"]))
        if z > 3:
            flagged_gt3.append((field, mean_last3, b["mean"]))

    changed = len(flagged_gt2) >= 2 or len(flagged_gt3) >= 1

    if not changed:
        return {
            "status": "normal",
            "days_of_data": total_days,
            "learning_progress": {"have": have, "need": MIN_BASELINE_DAYS},
            "card": None,
        }

    flagged = flagged_gt2 if flagged_gt2 else flagged_gt3
    what_changed_en = []
    what_changed_hi = []
    for field, mean_last3, baseline_mean in flagged:
        en, hi = _sentence_for(field, mean_last3, baseline_mean)
        what_changed_en.append(en)
        what_changed_hi.append(hi)

    elder = session.query(Elder).first()
    address = elder.address_term if elder else "Mummy"

    since = last3[0].date if last3 else None

    card = {
        "what_changed_en": what_changed_en,
        "what_changed_hi": what_changed_hi,
        "since": since,
        "based_on_days": len(rows),
        "next_actions": [
            {"label": f"Call {address}", "action": "call_elder"},
            {"label": "Open doctor summary", "action": "open_report"},
        ],
        "unknowns_en": "This may have a simple reason, like a bad night's sleep or a cold.",
        "unknowns_hi": "Iski koi simple wajah bhi ho sakti hai, jaise neend kam aana ya sardi.",
    }

    return {
        "status": "changed",
        "days_of_data": total_days,
        "learning_progress": {"have": have, "need": MIN_BASELINE_DAYS},
        "card": card,
    }
