"""Stages 4-7 through the API, with a scripted model."""

import json

import pytest
from fastapi.testclient import TestClient

import main
import session_state
from tests.conftest import is_verifier
from tests.test_orchestrator_pipeline import PLAN

H = {"X-Anthropic-Key": "sk-ant-test"}
EXERCISE = {"track": "code", "language": "javascript", "title": "תרגיל", "instructions": "כתוב פונקציה",
            "criteria": ["מחזירה ערך"]}


def script(verdicts=("accepted",), gaps=()):
    verdicts = list(verdicts)
    gaps = list(gaps)

    def check(prompt):
        return json.dumps({"verdict": verdicts.pop(0), "feedback": "משוב"})

    def grade(prompt):
        found = gaps.pop(0) if gaps else []
        return json.dumps({"grade": 60 if found else 95, "feedback": "משוב", "gaps": found})

    return [
        (is_verifier, "תקין"),
        (lambda s, p: "בונה תרגיל אחד" in s, json.dumps(EXERCISE)),
        (lambda s, p: "בודק פתרון" in s, check),
        (lambda s, p: "בסוף שיעור ותרגול" in s, json.dumps({"feedback": "כל הכבוד", "homework": "כתוב עוד"})),
        (lambda s, p: "בודק שיעורי בית" in s, grade),
        (lambda s, p: True, "תשובת המורה"),
    ]


def finished_lesson():
    session = session_state.create_session("פייתון", plan=json.loads(json.dumps(PLAN)))
    session.lesson.activity_index = len(PLAN["activities"])
    session.lesson = type(session.lesson)(plan=session.lesson.plan, activity_index=session.lesson.activity_index)
    return session


@pytest.fixture
def client():
    return TestClient(main.app)


def post(client, sid, step, body=None, status=200):
    r = client.post(f"/api/session/{sid}/after/{step}", headers=H, json=body)
    assert r.status_code == status, r.text
    return r.json().get("after") if status == 200 else r.json()["detail"]


def test_stages_open_only_when_the_lesson_is_over(client, fake_anthropic):
    fake_anthropic(script())
    session = session_state.create_session("פייתון", plan=PLAN)
    post(client, session.id, "start", status=409)
    assert client.get(f"/api/session/{session.id}/after").json() == {"after": None}


def test_the_whole_path_from_questions_to_summary(client, fake_anthropic):
    fake_anthropic(script(verdicts=["needs_work", "accepted"], gaps=[["לולאות"], []]))
    sid = finished_lesson().id
    assert post(client, sid, "start")["phase"] == "questions"

    state = post(client, sid, "question", {"text": "למה?"})
    assert state["current"]["answer"] == "תשובת המורה" and state["current"]["verified"] is True
    post(client, sid, "question", {"text": "ועוד?"}, status=409)  # one at a time
    assert post(client, sid, "understood", {"understood": False})["state"] == "verifying_understanding"
    assert post(client, sid, "understood", {"understood": True})["qa"][0]["understood"] is True

    state = post(client, sid, "practice")
    assert state["phase"] == "practice" and state["exercise"]["track"] == "code"
    assert state["exercise"]["language"] == "javascript"  # lets the client offer to run it
    assert post(client, sid, "attempt", {"text": "x"})["state"] == "attempting"
    assert post(client, sid, "attempt", {"text": "y"})["state"] == "done"

    state = post(client, sid, "feedback")
    assert state["homework"] == "כתוב עוד" and state["practice_solved"] is True
    state = post(client, sid, "homework", {"text": "ניסיון"})
    assert state["state"] == "following_up" and state["submissions"][-1]["gaps"] == ["לולאות"]
    assert post(client, sid, "homework", {"text": "שוב"})["state"] == "done"

    state = post(client, sid, "finish")
    assert state["phase"] == "summary" and state["state"] == "done"
    assert state["summary"]["grade"] == 95 and state["summary"]["questions"] == 1
    assert state["usage"]["calls"] > 0


def test_skipping_is_recorded_honestly(client, fake_anthropic):
    fake_anthropic(script())
    sid = finished_lesson().id
    post(client, sid, "question", {"text": "למה?"})
    state = post(client, sid, "practice")  # left the answer unconfirmed
    assert state["qa"][0]["understood"] is False
    assert post(client, sid, "feedback")["practice_solved"] is False
    summary = post(client, sid, "finish")["summary"]
    assert summary["grade"] is None and summary["unclear"] == ["למה?"]


def test_a_failed_model_call_leaves_the_stage_unchanged(client, fake_anthropic):
    fake_anthropic([(lambda s, p: True, "לא JSON")])
    sid = finished_lesson().id
    post(client, sid, "start")
    post(client, sid, "practice", status=502)
    assert client.get(f"/api/session/{sid}/after").json()["after"]["phase"] == "questions"


def test_empty_and_oversized_text_is_refused(client, fake_anthropic):
    fake_anthropic(script())
    sid = finished_lesson().id
    post(client, sid, "question", {"text": "  "}, status=422)
    post(client, sid, "question", {"text": "a" * 1001}, status=422)


def test_a_theory_exercise_has_no_language_and_a_bad_one_is_rejected(client, fake_anthropic):
    theory = {"track": "theory", "language": None, "title": "תרגיל", "instructions": "הסבר", "criteria": ["נכון"]}
    sid = finished_lesson().id
    fake_anthropic([(is_verifier, "תקין"), (lambda s, p: "בונה תרגיל אחד" in s, json.dumps(theory))])
    state = post(client, sid, "practice")
    assert state["exercise"]["track"] == "theory" and state["exercise"]["language"] is None

    bad = {**theory, "language": 5}  # not a string and not null
    sid = finished_lesson().id
    fake_anthropic([(is_verifier, "תקין"), (lambda s, p: "בונה תרגיל אחד" in s, json.dumps(bad))])
    post(client, sid, "practice", status=502)
