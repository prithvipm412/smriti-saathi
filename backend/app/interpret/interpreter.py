import re
import unicodedata

from rapidfuzz import fuzz

from .lexicons import (
    YES_PHRASES, NO_PHRASES, DISTRESS_PHRASES, PAUSE_PHRASES,
    REPEAT_DAY_PHRASES, REPEAT_TIME_PHRASES, REPEAT_FAMILY_PHRASES,
    MOOD_GOOD_PHRASES, MOOD_OKAY_PHRASES, MOOD_LOW_PHRASES,
)

DISTRESS_THRESHOLD = 75
PAUSE_THRESHOLD = 80
REPEAT_THRESHOLD = 80
YES_NO_THRESHOLD = 70
MOOD_THRESHOLD = 70

_PUNCT_RE = re.compile(r"[^\w\sऀ-ॿ]", re.UNICODE)
_SPACE_RE = re.compile(r"\s+")


def normalize(text: str) -> str:
    if not text:
        return ""
    text = unicodedata.normalize("NFC", text)
    text = text.lower().strip()
    text = _PUNCT_RE.sub(" ", text)
    text = _SPACE_RE.sub(" ", text).strip()
    return text


def score_against(text: str, phrases: list[str]) -> float:
    """Fuzzy-match normalized `text` against a lexicon of phrases.

    Short phrases (<=3 chars, e.g. "ha", "ji", "na") are noisy under
    partial-ratio style matching -- almost anything scores high against
    them -- so they require an exact whole-token match. Longer phrases
    match on exact substring containment, falling back to a bounded
    fuzzy whole-string comparison for ASR variants (missing spaces,
    slightly different word order).
    """
    if not text:
        return 0.0
    tokens = text.split()
    best = 0.0
    for phrase in phrases:
        if not phrase:
            continue
        if len(phrase) <= 3:
            if phrase in tokens:
                best = max(best, 100.0)
            continue
        if phrase in text:
            best = max(best, 100.0)
            continue
        # Fuzzy fallback for ASR noise (missing spaces, slightly different
        # wording): every word of the phrase must closely match some word
        # in the text. This avoids whole-string ratios being fooled by
        # shared common words (e.g. "nahi") between otherwise unrelated
        # phrases.
        phrase_tokens = phrase.split()
        matched = sum(
            1 for pt in phrase_tokens
            if any(fuzz.ratio(pt, tok) >= 85 for tok in tokens)
        )
        coverage = matched / len(phrase_tokens)
        if coverage >= 0.999:
            best = max(best, 95.0)
        elif coverage >= 0.75 and len(phrase_tokens) >= 3:
            best = max(best, 80.0)
    return best


def _max_score(alternatives: list[dict], phrases: list[str]) -> float:
    return max((score_against(a["norm"], phrases) for a in alternatives), default=0.0)


def interpret(alternatives: list[dict], expected: str, context: dict | None = None) -> dict:
    alts = [{"text": a.get("text", ""), "confidence": a.get("confidence", 0.0)} for a in (alternatives or [])]
    for a in alts:
        a["norm"] = normalize(a["text"])

    top_confidence = max((a["confidence"] for a in alts), default=0.0)
    max_len = max((len(a["norm"]) for a in alts), default=0)

    # 1. Distress is checked first, in every state, even inside noisy/unclear text.
    distress_score = _max_score(alts, DISTRESS_PHRASES)
    if distress_score >= DISTRESS_THRESHOLD:
        return {
            "intent": "distress", "value": None,
            "confidence": round(distress_score / 100, 2), "flags": ["distress"],
        }

    # 2. Pause command.
    pause_score = _max_score(alts, PAUSE_PHRASES)
    if pause_score >= PAUSE_THRESHOLD:
        return {
            "intent": "pause", "value": None,
            "confidence": round(pause_score / 100, 2), "flags": ["pause"],
        }

    # 3. Repeated questions.
    for kind, phrases in (("day", REPEAT_DAY_PHRASES), ("time", REPEAT_TIME_PHRASES), ("family", REPEAT_FAMILY_PHRASES)):
        rscore = _max_score(alts, phrases)
        if rscore >= REPEAT_THRESHOLD:
            return {
                "intent": "repeat", "value": kind,
                "confidence": round(rscore / 100, 2), "flags": [f"repeat_question:{kind}"],
            }

    # 4. Contradiction: both yes and no tokens present.
    yes_score = _max_score(alts, YES_PHRASES)
    no_score = _max_score(alts, NO_PHRASES)
    yes_match = yes_score >= YES_NO_THRESHOLD
    no_match = no_score >= YES_NO_THRESHOLD
    if yes_match and no_match:
        return {
            "intent": "unclear", "value": None,
            "confidence": round(min(yes_score, no_score) / 100, 2), "flags": ["contradiction"],
        }

    # 5. Too short to trust, regardless of confidence.
    if max_len < 2:
        return {"intent": "unclear", "value": None, "confidence": round(top_confidence, 2), "flags": []}

    # Chrome's SpeechRecognition frequently reports confidence 0 (or omits
    # it) for short Hindi replies -- that's "unknown", not "very low". Only
    # a *real*, nonzero confidence below 0.3 is treated as untrustworthy;
    # zero/missing confidence still gets to match the expected lexicon below.
    confidence_known_low = 0 < top_confidence < 0.3

    def scaled_confidence(score: float) -> float:
        if top_confidence <= 0:
            return 0.7
        return round(top_confidence * (score / 100), 2)

    if expected == "yes_no":
        if yes_match:
            # Medicine-taken safety: a clear YES match is accepted no matter
            # what ASR confidence Chrome reported. Contradictions and
            # non-matches are already ruled out above / below.
            return {"intent": "yes", "value": "yes", "confidence": scaled_confidence(yes_score), "flags": []}
        if no_match and not confidence_known_low:
            return {"intent": "no", "value": "no", "confidence": scaled_confidence(no_score), "flags": []}

    if expected == "mood":
        good = _max_score(alts, MOOD_GOOD_PHRASES)
        okay = _max_score(alts, MOOD_OKAY_PHRASES)
        low = _max_score(alts, MOOD_LOW_PHRASES)
        best_kind, best_score = max((("good", good), ("okay", okay), ("low", low)), key=lambda t: t[1])
        if best_score >= MOOD_THRESHOLD and not confidence_known_low:
            return {"intent": "mood", "value": best_kind, "confidence": scaled_confidence(best_score), "flags": []}

    # Nothing expected matched. Zero/missing or real-low confidence means we
    # can't trust the recognizer enough to call it "off topic" -- it's
    # unclear. Only a reasonably confident, unmatched utterance is off topic.
    if top_confidence < 0.3:
        return {"intent": "unclear", "value": None, "confidence": round(top_confidence, 2), "flags": []}
    return {"intent": "off_topic", "value": None, "confidence": round(top_confidence, 2), "flags": []}
