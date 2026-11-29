from rapidfuzz import fuzz

from ..interpret.interpreter import normalize

MATCH_THRESHOLD = 85


def _all_tokens(alternatives: list[dict]) -> list[str]:
    tokens: list[str] = []
    for alt in alternatives:
        tokens.extend(normalize(alt.get("text", "")).split())
    return tokens


def word_found(alternatives: list[dict], forms: list[str]) -> bool:
    tokens = _all_tokens(alternatives)
    norm_forms = [normalize(f) for f in forms]
    for form in norm_forms:
        if not form:
            continue
        if any(form == tok for tok in tokens):
            return True
        if len(form) > 3:
            for tok in tokens:
                if fuzz.ratio(tok, form) >= MATCH_THRESHOLD:
                    return True
    return False


def count_words_found(alternatives: list[dict], word_entries: list[dict]) -> int:
    return sum(1 for w in word_entries if word_found(alternatives, w["forms"]))
