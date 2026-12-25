import json

import pytest
from fastapi.testclient import TestClient

import main
import track_service
from domain.learner import LearnerProfile
from project_builder import build_project, validate_project
from tests.test_track_builder import COVERAGE_OK, SRC, builder, track_json
from tests.test_track_service import ANALYSIS, PROFILE
from track_builder import TrackBuildError, track_from_dict


def two_course_track():
    t = track_json()
    t["courses"].append({"id": "c2", "title": "קורס ב", "units": [{
        "id": "u2", "title": "מתקדם", "goal": "ג", "depth": "practical", "components": [
            {"kind": "reading", "title": "ק", "url": "https://good.example/a", "minutes": 5},
            {"kind": "quiz", "title": "ב", "minutes": 5},
            {"kind": "discussion", "title": "ד", "topic": "נ", "minutes": 5}]}]})
    return track_from_dict(t)


def project(stages=None):
    return {"title": "אפליקציה", "description": "בונים אפליקציה", "deliverable": "אפליקציה עובדת",
            "stages": stages if stages is not None else [
                {"unit_id": "u1", "task": "שלד", "output": "דף"}, {"unit_id": "u2", "task": "לוגיקה", "output": "קוד"}]}


def test_valid_project_has_no_issues():
    assert validate_project(project(), two_course_track()) == []


@pytest.mark.parametrize("stages,fragment", [
    ([{"unit_id": "u1", "task": "x", "output": "y"}], "קורס ב"),  # second course ignored
    ([{"unit_id": "zzz", "task": "x", "output": "y"}], "לא קיימת"),
    ([{"unit_id": "u2", "task": "x", "output": "y"}, {"unit_id": "u1", "task": "x", "output": "y"}], "מוקדמת"),
    ([{"unit_id": "u1", "task": "", "output": "y"}], "חסרה משימה"),
    ([], "אין שלבים"),
])
def test_invalid_projects(stages, fragment):
    assert fragment in " ".join(validate_project(project(stages), two_course_track()))


@pytest.fixture
def client():
    track_service.TRACKS.clear()
    return TestClient(main.app)


CHECK_OK = (lambda s, p: "בודק עקביות" in s, json.dumps({"issues": []}))


def drafted(client, fake_anthropic, *project_replies):
    it = iter(project_replies)
    fake_anthropic([ANALYSIS, builder(json.dumps(track_json())), COVERAGE_OK, CHECK_OK,
                    (lambda s, p: "מתכנן פרויקט" in s, lambda p: next(it))])
    tid = client.post("/api/track/draft", headers={"X-Anthropic-Key": "k"},
                      json={"goal": "ללמוד", "profile": PROFILE, "sources": SRC}).json()["id"]
    return tid


H = {"X-Anthropic-Key": "k"}
ONE_UNIT = [{"unit_id": "u1", "task": "שלד", "output": "דף"}]


def test_project_requires_an_approved_track(client, fake_anthropic):
    tid = drafted(client, fake_anthropic, json.dumps(project(ONE_UNIT)))
    r = client.post(f"/api/track/{tid}/project", headers=H, json={})
    assert r.status_code == 409 and "approved" in r.text


def test_define_revise_and_approve_project(client, fake_anthropic):
    first = project(ONE_UNIT)
    revised = {**first, "title": "גרסה שנייה"}
    tid = drafted(client, fake_anthropic, json.dumps(first), json.dumps(revised))
    client.post(f"/api/track/{tid}/approve")
    body = client.post(f"/api/track/{tid}/project", headers=H, json={}).json()
    assert body["state"] == "defining_project" and body["project"]["title"] == "אפליקציה"
    body = client.post(f"/api/track/{tid}/project", headers=H, json={"feedback": "שם אחר"}).json()
    assert body["project"]["title"] == "גרסה שנייה"
    done = client.post(f"/api/track/{tid}/project/approve").json()
    assert done["state"] == "building_presentations"


def test_failed_revision_keeps_previous_project(client, fake_anthropic):
    good = project(ONE_UNIT)
    bad = json.dumps(project([{"unit_id": "nope", "task": "x", "output": "y"}]))
    tid = drafted(client, fake_anthropic, json.dumps(good), bad, bad, bad)
    client.post(f"/api/track/{tid}/approve")
    client.post(f"/api/track/{tid}/project", headers=H, json={})
    r = client.post(f"/api/track/{tid}/project", headers=H, json={"feedback": "x"})
    assert r.status_code == 502 and r.json()["detail"]["issues"]
    assert client.get(f"/api/track/{tid}").json()["project"]["title"] == "אפליקציה"


def test_a_contradiction_found_by_the_reviewer_is_sent_back_to_the_designer(fake_anthropic):
    designs, verdicts = [], iter([{"issues": ["שלב 3 בוחר מחדש"]}, {"issues": []}])

    def design(prompt):
        designs.append(prompt)
        return json.dumps(project())

    fake_anthropic([(lambda s, p: "בודק עקביות" in s, lambda p: json.dumps(next(verdicts))),
                    (lambda s, p: "מתכנן פרויקט" in s, design)])
    profile = LearnerProfile(**{"topic": "ללמוד", **PROFILE})
    build_project("ללמוד", profile, two_course_track(), "k", feedback="קצר יותר")
    assert len(designs) == 2 and "שלב 3 בוחר מחדש" in designs[1]
    assert "קצר יותר" in designs[1]  # the learner's request is not dropped on the second round


def test_a_reviewer_that_cannot_answer_is_not_approval(fake_anthropic):
    fake_anthropic([(lambda s, p: "בודק עקביות" in s, "לא יודע"),
                    (lambda s, p: "מתכנן פרויקט" in s, json.dumps(project()))])
    with pytest.raises(TrackBuildError):
        build_project("ללמוד", LearnerProfile(**{"topic": "ללמוד", **PROFILE}), two_course_track(), "k")
