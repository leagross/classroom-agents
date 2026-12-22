import json

import pytest
from fastapi.testclient import TestClient

import main
import track_service
from tests.conftest import is_verifier
from tests.test_project import ONE_UNIT, project
from tests.test_project_work import H
from tests.test_track_builder import COVERAGE_OK, SRC, builder
from tests.test_track_service import ANALYSIS, PROFILE

QUIZ = [{"question": f"שאלה {i}", "options": ["א", "ב", "ג", "ד"], "correct_index": i % 4,
         "explanation": f"הסבר {i}"} for i in range(4)]


def rich_track():
    return {"title": "מסלול", "requires": {}, "courses": [{"id": "c1", "title": "קורס", "units": [{
        "id": "u1", "title": "מבוא", "goal": "להבין", "depth": "basics", "components": [
            {"kind": "reading", "title": "הסבר כתוב", "minutes": 10},
            {"kind": "reading", "title": "מאמר חיצוני", "url": "https://good.example/a", "minutes": 10},
            {"kind": "quiz", "title": "בוחן", "minutes": 5},
            {"kind": "discussion", "title": "דיון", "topic": "מבוא", "minutes": 5},
            {"kind": "mini_project", "title": "פרויקטון", "minutes": 5}]}]}]}


class Script:
    """Replies for the unit-content agents, counting calls."""

    def __init__(self, verdicts=("תקין",)):
        self.verdicts = list(verdicts)
        self.calls = {"reading": 0, "quiz": 0, "brief": 0, "verify": 0}

    def rules(self):
        def reading(p):
            self.calls["reading"] += 1
            return f"## כותרת\nטקסט מספר {self.calls['reading']}"

        def verify(p):
            self.calls["verify"] += 1
            return self.verdicts.pop(0) if len(self.verdicts) > 1 else self.verdicts[0]

        def quiz(p):
            self.calls["quiz"] += 1
            return json.dumps(QUIZ)

        def brief(p):
            self.calls["brief"] += 1
            return "## מה בונים\nמשהו"

        return [(lambda s, p: is_verifier(s, p), verify),
                (lambda s, p: "כותב חומר לימוד כתוב" in s, reading),
                (lambda s, p: "כותב בוחן קצר" in s, quiz),
                (lambda s, p: "כותב הנחיות לפרויקטון" in s, brief)]


@pytest.fixture
def client():
    track_service.TRACKS.clear()
    return TestClient(main.app)


def approved_track(client, fake_anthropic, uploads=None):
    fake_anthropic([ANALYSIS, builder(json.dumps(rich_track())), COVERAGE_OK])
    body = {"goal": "ללמוד", "profile": {**PROFILE, "time_budget_minutes": 35}, "sources": SRC}
    if uploads:
        body["uploads"] = uploads
    r = client.post("/api/track/draft", headers=H, json=body)
    assert r.status_code == 200, r.text
    tid = r.json()["id"]
    client.post(f"/api/track/{tid}/approve")
    return tid


def test_unapproved_track_has_no_unit_pages(client, fake_anthropic):
    fake_anthropic([ANALYSIS, builder(json.dumps(rich_track())), COVERAGE_OK])
    tid = client.post("/api/track/draft", headers=H, json={"goal": "ל", "profile": PROFILE, "sources": SRC}).json()["id"]
    assert client.get(f"/api/track/{tid}/unit/u1").status_code == 409


def test_generates_writes_only_what_has_no_link_and_hides_answers(client, fake_anthropic):
    tid = approved_track(client, fake_anthropic)
    s = Script()
    fake_anthropic(s.rules())
    r = client.post(f"/api/track/{tid}/unit/u1/content", headers=H)
    assert r.status_code == 200, r.text
    view = r.json()
    comps = {c["title"]: c for c in view["components"]}
    assert comps["הסבר כתוב"]["reading"]["kind"] == "written" and comps["הסבר כתוב"]["reading"]["verified"] is True
    assert comps["מאמר חיצוני"]["reading"]["kind"] == "link"
    assert "מה בונים" in comps["פרויקטון"]["brief"]
    assert s.calls["reading"] == 1 and s.calls["quiz"] == 1 and s.calls["brief"] == 1
    assert "correct_index" not in json.dumps(view) and "הסבר 0" not in json.dumps(view)
    assert len(view["quiz"]) == 4 and view["quiz_grounded"] is True
    # idempotent: a second call writes nothing
    client.post(f"/api/track/{tid}/unit/u1/content", headers=H)
    assert s.calls == {"reading": 1, "quiz": 1, "brief": 1, "verify": 1}


def test_failed_fact_check_is_retried_then_flagged(client, fake_anthropic):
    tid = approved_track(client, fake_anthropic)
    s = Script(verdicts=("טעות: שם שגוי",))  # never passes
    fake_anthropic(s.rules())
    view = client.post(f"/api/track/{tid}/unit/u1/content", headers=H).json()
    reading = next(c for c in view["components"] if c["title"] == "הסבר כתוב")["reading"]
    assert reading["verified"] is False
    assert s.calls["reading"] == 3  # first write + 2 corrections


def test_one_failed_check_then_pass_gets_a_corrected_text(client, fake_anthropic):
    tid = approved_track(client, fake_anthropic)
    s = Script(verdicts=("טעות: x", "תקין"))
    fake_anthropic(s.rules())
    view = client.post(f"/api/track/{tid}/unit/u1/content", headers=H).json()
    reading = next(c for c in view["components"] if c["title"] == "הסבר כתוב")["reading"]
    assert reading["verified"] is True and "טקסט מספר 2" in reading["text"]


def test_quiz_grading(client, fake_anthropic):
    tid = approved_track(client, fake_anthropic)
    fake_anthropic(Script().rules())
    client.post(f"/api/track/{tid}/unit/u1/content", headers=H)
    url = f"/api/track/{tid}/unit/u1/quiz"
    r = client.post(url, json={"answers": [0, 1, None, 0]}).json()  # right, right, unanswered, wrong
    assert r["score"] == 2 and r["total"] == 4
    assert [x["correct"] for x in r["results"]] == [True, True, False, False]
    assert r["results"][2]["explanation"] == "הסבר 2"
    assert client.post(url, json={"answers": [0]}).status_code == 422
    assert client.get(f"/api/track/{tid}/unit/u1").json()["attempts"] == [{"score": 2, "total": 4}]


def test_quiz_before_content_is_refused(client, fake_anthropic):
    tid = approved_track(client, fake_anthropic)
    assert client.post(f"/api/track/{tid}/unit/u1/quiz", json={"answers": [0, 0, 0, 0]}).status_code == 409


def test_upload_reading_uses_the_students_text_and_a_bad_quiz_is_an_error(client, fake_anthropic):
    track = rich_track()
    comps = track["courses"][0]["units"][0]["components"]
    comps[0] = {"kind": "reading", "title": "הסיכום שלי", "upload_id": "PLACEHOLDER", "minutes": 10}
    import re

    def build(p):
        uid = re.search(r"- (\w{8}) \| הסיכום", p).group(1)
        comps[0]["upload_id"] = uid
        return json.dumps(track)

    fake_anthropic([ANALYSIS, (lambda s, p: "בונה מסלולי" in s, build), COVERAGE_OK])
    r = client.post("/api/track/draft", headers=H, json={
        "goal": "ל", "profile": {**PROFILE, "time_budget_minutes": 35}, "sources": SRC,
        "uploads": [{"title": "הסיכום שלי", "text": "תוכן מיוחד של התלמיד"}]})
    tid = r.json()["id"]
    client.post(f"/api/track/{tid}/approve")
    s = Script()
    fake_anthropic(s.rules())
    view = client.post(f"/api/track/{tid}/unit/u1/content", headers=H).json()
    first = view["components"][0]["reading"]
    assert first["kind"] == "upload" and first["text"] == "תוכן מיוחד של התלמיד"
    assert s.calls["reading"] == 0  # nothing written over the student's own material

    track_service.TRACKS[tid].content.clear()
    fake_anthropic([*s.rules()[:1], (lambda s_, p: "כותב בוחן קצר" in s_, "לא JSON"), *s.rules()[3:]])
    assert client.post(f"/api/track/{tid}/unit/u1/content", headers=H).status_code == 502
    assert "u1" not in track_service.TRACKS[tid].content  # nothing half-written was kept
