import random

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..db import get_session
from ..clock import fmt, virtual_now
from ..models import GameSession, FamilyMember
from ..games.words import WORD_BANK, FILLER_QUESTIONS, NUMBER_WORDS
from ..games.adapt import next_level_after
from ..games.scoring import count_words_found, word_found
from ..audit import log

router = APIRouter()

GAME_TYPES = ["words", "photo", "sequence"]

PRAISE_MESSAGES = ["Bahut achha!", "Shaandaar!", "Bahut badhiya khela aapne!"]
PRAISE_NONE = "Koi baat nahi, kal phir khelenge."


@router.get("/api/games/next")
def games_next(session: Session = Depends(get_session)):
    count = session.query(GameSession).count()
    game_type = GAME_TYPES[count % len(GAME_TYPES)]
    now = fmt(virtual_now(session))

    if game_type == "words":
        level = next_level_after(session, "words")
        chosen = random.sample(WORD_BANK, min(level, len(WORD_BANK)))
        filler = random.choice(FILLER_QUESTIONS)
        game = GameSession(type="words", level=level, words=chosen, created_at=now, completed=False)
        session.add(game)
        session.commit()
        return {
            "session_id": game.id, "type": "words", "level": level,
            "words": [{"display": w["display"], "tts": w["tts"]} for w in chosen],
            "filler_question": filler,
        }

    if game_type == "sequence":
        level = next_level_after(session, "sequence")
        chosen = random.sample(NUMBER_WORDS, min(level, len(NUMBER_WORDS)))
        game = GameSession(type="sequence", level=level, sequence=chosen, created_at=now, completed=False)
        session.add(game)
        session.commit()
        return {
            "session_id": game.id, "type": "sequence", "level": level,
            "sequence": [n["display"] for n in chosen],
        }

    # photo
    members = session.query(FamilyMember).all()
    if not members:
        raise HTTPException(status_code=400, detail="No family members to show")
    member = random.choice(members)
    game = GameSession(type="photo", level=1, family_id=member.id, created_at=now, completed=False)
    session.add(game)
    session.commit()
    return {
        "session_id": game.id, "type": "photo", "level": 1,
        "photo": {"family_id": member.id, "url": f"/api/family/{member.id}/photo"},
    }


class Alternative(BaseModel):
    text: str
    confidence: float


class GameResultBody(BaseModel):
    session_id: int
    alternatives: list[Alternative]


@router.post("/api/games/result")
def games_result(body: GameResultBody, session: Session = Depends(get_session)):
    game = session.get(GameSession, body.session_id)
    if game is None:
        raise HTTPException(status_code=404, detail="Game session not found")

    alternatives = [{"text": a.text, "confidence": a.confidence} for a in body.alternatives]

    if game.type == "words":
        correct = count_words_found(alternatives, game.words or [])
        total = len(game.words or [])
    elif game.type == "sequence":
        correct = count_words_found(alternatives, game.sequence or [])
        total = len(game.sequence or [])
    else:  # photo
        total = 1
        member = session.query(FamilyMember).filter(FamilyMember.id == game.family_id).first()
        forms = []
        if member is not None:
            forms = list(member.aliases or []) + [member.name, member.relation]
        correct = 1 if member is not None and word_found(alternatives, forms) else 0

    score = round(correct / total, 2) if total else 0.0
    game.correct = correct
    game.total = total
    game.score = score
    game.completed = True
    session.commit()

    next_level = next_level_after(session, game.type)
    praise = PRAISE_NONE if correct == 0 else random.choice(PRAISE_MESSAGES)

    log(session, actor="elder", action="game.result", details={
        "session_id": game.id, "type": game.type, "correct": correct, "total": total, "score": score,
    })

    return {"correct": correct, "total": total, "score": score, "praise": praise, "next_level": next_level}
