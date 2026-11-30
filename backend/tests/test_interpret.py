from app.interpret.interpreter import interpret


def alt(text, confidence=0.85):
    return [{"text": text, "confidence": confidence}]


def test_yes_latin():
    r = interpret(alt("haan le liya"), "yes_no")
    assert r["intent"] == "yes"
    assert r["confidence"] >= 0.6


def test_yes_devanagari():
    r = interpret(alt("हाँ ले ली", 0.82), "yes_no")
    assert r["intent"] == "yes"
    assert r["confidence"] > 0


def test_no_latin():
    r = interpret(alt("nahi li"), "yes_no")
    assert r["intent"] == "no"


def test_no_devanagari():
    r = interpret(alt("नहीं ली"), "yes_no")
    assert r["intent"] == "no"


def test_hinglish_mixed():
    r = interpret(alt("haan maine dawai le li thi", 0.8), "yes_no")
    assert r["intent"] == "yes"


def test_contradiction_is_unclear():
    r = interpret(alt("haan... nahi... pata nahi"), "yes_no")
    assert r["intent"] == "unclear"
    assert "contradiction" in r["flags"]


def test_distress_detected_inside_noisy_unclear_text():
    r = interpret(alt("umm pata nahi kal se dard ho raha hai thoda", 0.5), "free")
    assert r["intent"] == "distress"
    assert "distress" in r["flags"]


def test_distress_devanagari():
    r = interpret(alt("मदद करो मुझे चक्कर आ रहा है", 0.6), "free")
    assert r["intent"] == "distress"


def test_distress_overrides_low_confidence():
    r = interpret([{"text": "gir gayi", "confidence": 0.2}], "yes_no")
    assert r["intent"] == "distress"


def test_medicine_taken_accepted_even_on_low_confidence():
    # A clear YES lexicon match is accepted regardless of ASR confidence
    # (medicine-taken safety), but the reported confidence still reflects
    # how little we trust the ASR's own score.
    r = interpret(alt("haan", 0.3), "yes_no")
    assert r["intent"] == "yes"
    assert r["confidence"] < 0.6


def test_medicine_never_taken_on_low_match_confidence():
    r = interpret(alt("haan", 0.5), "yes_no")
    # confidence must stay below the 0.6 "taken" threshold when ASR confidence is itself borderline
    assert r["intent"] in ("yes", "unclear")
    if r["intent"] == "yes":
        assert r["confidence"] <= 0.55


def test_pause_command_latin():
    r = interpret(alt("smriti band karo"), "free")
    assert r["intent"] == "pause"
    assert "pause" in r["flags"]


def test_pause_command_devanagari():
    r = interpret(alt("बंद करो"), "free")
    assert r["intent"] == "pause"


def test_repeat_question_day():
    r = interpret(alt("aaj kaunsa din hai"), "free")
    assert r["intent"] == "repeat"
    assert "repeat_question:day" in r["flags"]


def test_repeat_question_time():
    r = interpret(alt("kitne baje hain"), "free")
    assert r["intent"] == "repeat"
    assert "repeat_question:time" in r["flags"]


def test_repeat_question_family():
    r = interpret(alt("rohan kahan hai"), "free")
    assert r["intent"] == "repeat"
    assert "repeat_question:family" in r["flags"]


def test_mood_good():
    r = interpret(alt("achha hai"), "mood")
    assert r["intent"] == "mood"
    assert r["value"] == "good"


def test_mood_low():
    r = interpret(alt("thaki hui hoon"), "mood")
    assert r["intent"] == "mood"
    assert r["value"] == "low"


def test_off_topic():
    r = interpret(alt("TV pe cricket match chal raha hai zor se", 0.9), "yes_no")
    assert r["intent"] == "off_topic"
    assert r["flags"] == []


def test_yes_phrases_accepted_at_zero_confidence():
    # Chrome's SpeechRecognition often reports confidence 0 for short
    # Hindi replies. A confidence of 0 is "unknown", not "very low", so a
    # clear YES lexicon match must still be accepted.
    for text in ["ha", "ho gaya", "khana ho gaya", "dawai le liya", "हां हो गया", "दवाई ले लिया"]:
        r = interpret(alt(text, 0.0), "yes_no")
        assert r["intent"] == "yes", f"{text!r} should be yes at confidence 0, got {r}"
        assert r["confidence"] == 0.7


def test_yes_phrases_accepted_when_confidence_missing():
    r = interpret([{"text": "ho gaya"}], "yes_no")
    assert r["intent"] == "yes"
    assert r["confidence"] == 0.7


def test_no_phrases_accepted_at_zero_confidence():
    for text in ["nahi kiya", "nahi khaya", "नहीं किया", "नहीं खाया"]:
        r = interpret(alt(text, 0.0), "yes_no")
        assert r["intent"] == "no", f"{text!r} should be no at confidence 0, got {r}"
        assert r["confidence"] == 0.7


def test_no_rejected_on_real_low_nonzero_confidence():
    # Unlike YES, a NO at a real (nonzero) low confidence is still
    # distrusted -- declining medicine is higher-stakes than confirming it.
    r = interpret(alt("nahi", 0.15), "yes_no")
    assert r["intent"] == "unclear"


def test_mood_accepted_at_zero_confidence():
    r = interpret(alt("achha hai", 0.0), "mood")
    assert r["intent"] == "mood"
    assert r["value"] == "good"
    assert r["confidence"] == 0.7


def test_unrelated_text_stays_unclear_at_zero_confidence():
    r = interpret(alt("TV pe cricket match chal raha hai zor se", 0.0), "yes_no")
    assert r["intent"] == "unclear"


def test_distress_still_wins_over_yes_at_zero_confidence():
    r = interpret(alt("dard ho raha hai haan", 0.0), "yes_no")
    assert r["intent"] == "distress"


def test_best_match_is_used_even_when_its_not_the_first_alternative():
    alternatives = [
        {"text": "TV pe cricket match chal raha hai", "confidence": 0.4},
        {"text": "haan le liya", "confidence": 0.3},
    ]
    r = interpret(alternatives, "yes_no")
    assert r["intent"] == "yes"


def test_new_yes_phrases():
    for text in ["done", "ho gaya ji", "kar li", "le liya ji", "haan haan", "हाँ हाँ", "ठीक है जी", "हो गई"]:
        r = interpret(alt(text), "yes_no")
        assert r["intent"] == "yes", f"{text!r} should be yes"


def test_new_no_phrases():
    for text in ["nahi kiya", "नहीं किया"]:
        r = interpret(alt(text), "yes_no")
        assert r["intent"] == "no", f"{text!r} should be no"


def test_short_text_is_unclear():
    r = interpret(alt("a", 0.9), "yes_no")
    assert r["intent"] == "unclear"


def test_empty_alternatives():
    r = interpret([], "yes_no")
    assert r["intent"] == "unclear"
