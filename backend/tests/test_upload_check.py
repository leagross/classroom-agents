import pytest
from fastapi.testclient import TestClient

import main
import track_service
from upload_check import NotTextError, problem_with

HEBREW = "זהו טקסט רגיל בעברית.\nשורה שנייה, עם נקודה.\n\tוהזחה."


@pytest.mark.parametrize("text", [HEBREW, "plain English\r\nwith CRLF", "# Markdown\n\n- item", "קוד: print('hi')  # ✓ ✗"])
def test_real_text_passes(text):
    assert problem_with(text) is None


@pytest.mark.parametrize("text,word", [
    ("%PDF-1.7\n%\xe2\xe3\xcf\xd3\n1 0 obj", "PDF"),
    ("PK\x03\x04\x14\x00\x00\x00", "ZIP"),
    ("\x7fELF\x02\x01\x01", "תוכנה"),
    ("MZ\x90\x00\x03", "תוכנה"),
    ("\x89PNG\r\n\x1a\n", "תמונה"),
])
def test_known_binary_formats_are_named(text, word):
    assert word in problem_with(text)


def test_nul_bytes_and_garbage_are_refused():
    assert problem_with("hello\x00world")
    assert problem_with("ok " + "\ufffd" * 30 + " ok")  # a binary decoded with replacement characters
    assert problem_with("a\x01\x02\x03\x04\x05b" * 10)


def test_a_stray_replacement_character_in_a_long_text_is_fine():
    assert problem_with("טקסט תקין " * 200 + "\ufffd") is None


def test_clean_uploads_names_the_offending_file():
    with pytest.raises(NotTextError, match="סיכום"):
        track_service.clean_uploads([{"title": "סיכום", "text": "%PDF-1.4 binary"}])
    assert len(track_service.clean_uploads([{"title": "ok", "text": HEBREW}, {"title": "empty", "text": "  "}])) == 1


def test_draft_refuses_a_renamed_binary_before_any_model_call(fake_anthropic):
    calls = fake_anthropic([(lambda s, p: True, "should never be asked")])
    r = TestClient(main.app).post("/api/track/draft", headers={"X-Anthropic-Key": "k"}, json={
        "goal": "ללמוד", "profile": {"topic": "ללמוד", "time_budget_minutes": 300, "target_depth": "practical",
                                      "starting_level": "beginner"},
        "uploads": [{"title": "notes", "text": "PK\x03\x04zipdata"}]})
    assert r.status_code == 422 and "notes" in r.json()["detail"]
    assert calls.messages.calls == []
