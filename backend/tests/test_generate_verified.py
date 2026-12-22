import pytest

from domain import teacher_actions as ta


@pytest.fixture
def verdicts(monkeypatch):
    """verify_answer answers from a script: True = clean, a string = the problem found."""
    script, seen = [], []

    def fake(topic, answer, api_key=None):
        seen.append(answer)
        v = script.pop(0)
        return (True, "") if v is True else (False, v)

    monkeypatch.setattr(ta, "verify_answer", fake)
    return script, seen


def writer(*texts):
    notes = []
    it = iter(texts)

    def generate(note):
        notes.append(note)
        return next(it)

    return generate, notes


def test_clean_first_attempt_is_returned_without_correcting(verdicts):
    script, _ = verdicts
    script.append(True)
    gen, notes = writer("טקסט")
    assert ta.generate_verified(gen, "נושא") == ta.Verified("טקסט", True)
    assert notes == [""]


def test_a_factual_error_is_corrected_with_the_reason(verdicts):
    script, _ = verdicts
    script += ["הבירה היא לא X", True]
    gen, notes = writer("שגוי", "מתוקן")
    assert ta.generate_verified(gen, "נושא") == ta.Verified("מתוקן", True)
    assert notes[0] == "" and "הבירה היא לא X" in notes[1] and notes[1] == ta.correction_note("הבירה היא לא X")


def test_exhausted_retries_return_the_last_text_flagged_unverified(verdicts):
    script, seen = verdicts
    script += ["א", "ב"]
    gen, notes = writer("ניסיון 1", "ניסיון 2", "ניסיון 3")
    r = ta.generate_verified(gen, "נושא")
    assert r == ta.Verified("ניסיון 3", False)
    assert len(notes) == ta.MAX_VERIFY_RETRIES + 1
    assert seen == ["ניסיון 1", "ניסיון 2"]  # the live path does not spend a check on the last one


def test_recheck_last_can_still_confirm_the_final_correction(verdicts):
    script, seen = verdicts
    script += ["א", "ב", True]
    gen, _ = writer("1", "2", "3")
    assert ta.generate_verified(gen, "נושא", recheck_last=True) == ta.Verified("3", True)
    assert seen == ["1", "2", "3"]


def test_recheck_last_flags_when_the_final_correction_is_still_wrong(verdicts):
    script, _ = verdicts
    script += ["א", "ב", "ג"]
    gen, _ = writer("1", "2", "3")
    assert ta.generate_verified(gen, "נושא", recheck_last=True) == ta.Verified("3", False)


def test_an_empty_correction_keeps_the_previous_attempt(verdicts):
    script, seen = verdicts
    script += ["שגיאה", True]
    gen, _ = writer("מקורי", "")
    assert ta.generate_verified(gen, "נושא") == ta.Verified("מקורי", True)
    assert seen == ["מקורי", "מקורי"]
