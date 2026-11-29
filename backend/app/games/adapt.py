from sqlalchemy.orm import Session

from ..models import GameSession

LEVEL_BOUNDS = {
    "words": (2, 5, 3),
    "sequence": (3, 5, 3),
    "photo": (1, 1, 1),
}


def _is_good(row: GameSession) -> bool:
    return row.total not in (None, 0) and (row.correct or 0) / row.total >= 2 / 3


def _is_bad(row: GameSession) -> bool:
    return row.total not in (None, 0) and (row.correct or 0) / row.total <= 1 / 3


def next_level_after(session: Session, game_type: str) -> int:
    """Adapts difficulty from the most recently completed sessions of this type.

    Word recall: +1 level after 3 sessions scoring >= 2/3; -1 after 2
    sessions scoring <= 1/3 (bounds 2..5). Sequence uses the same shape
    for its length (bounds 3..5). Photo naming has no difficulty levels.
    """
    min_level, max_level, default = LEVEL_BOUNDS.get(game_type, (1, 5, 3))
    recent = (
        session.query(GameSession)
        .filter(GameSession.type == game_type, GameSession.completed == True)  # noqa: E712
        .order_by(GameSession.id.desc())
        .limit(3)
        .all()
    )
    if not recent:
        return default
    level = recent[0].level
    if len(recent) >= 3 and all(_is_good(r) for r in recent[:3]):
        return min(max_level, level + 1)
    if len(recent) >= 2 and all(_is_bad(r) for r in recent[:2]):
        return max(min_level, level - 1)
    return level
