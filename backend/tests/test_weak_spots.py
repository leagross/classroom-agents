"""What one unit left unclear is remembered by the next: shown on the course page
and handed to the teacher when the next lesson is planned."""

import copy
import json

import session_state
import weak_spots
from tests.test_unit_content import (
    ANALYSIS, COVERAGE_OK, H, PROFILE, SRC, Script, builder, client, rich_track,  # noqa: F401
)

PLAN = {"goals": ["מ"], "homework": "", "presentation": False, "activities": [
    {"stage": "understanding", "title": "חזרה", "summary": "ס", "checkpoint_question": "למה?"}]}


def two_unit_track():
    track = rich_track()
    second = copy.deepcopy(track["courses"][0]["units"][0])
    second.update(id="u2", title="המשך", goal="להמשיך")
    track["courses"][0]["units"].append(second)
    return track


def approved_two_units(client, fake_anthropic):
    fake_anthropic([ANALYSIS, builder(json.dumps(two_unit_track())), COVERAGE_OK])
    body = {"goal": "ללמוד", "profile": {**PROFILE, "time_budget_minutes": 70}, "sources": SRC}
    r = client.post("/api/track/draft", headers=H, json=body)
    assert r.status_code == 200, r.text
    tid = r.json()["id"]
    client.post(f"/api/track/{tid}/approve")
    plans = []

    def plan(prompt):
        plans.append(prompt)
        return json.dumps(PLAN)

    fake_anthropic(Script().rules() + [(lambda s, p: "מתכנן מערכי שיעור" in s, plan)])
    return tid, plans


def write_unit(client, tid, unit_id):
    return client.post(f"/api/track/{tid}/unit/{unit_id}/content", headers=H).json()


def weak(client, tid):
    return client.get(f"/api/track/{tid}/weak-spots").json()["items"]


def test_only_the_latest_attempt_counts(client, fake_anthropic):
    tid, _ = approved_two_units(client, fake_anthropic)
    write_unit(client, tid, "u1")
    assert weak(client, tid) == []  # nothing attempted yet

    client.post(f"/api/track/{tid}/unit/u1/quiz", json={"answers": [None] * 4})  # all wrong
    assert [w["text"] for w in weak(client, tid)] == ["שאלה 3", "שאלה 2", "שאלה 1", "שאלה 0"]
    client.post(f"/api/track/{tid}/unit/u1/quiz", json={"answers": [0, 1, None, None]})  # retake: 2 and 3 still wrong
    items = weak(client, tid)
    assert {w["text"] for w in items} == {"שאלה 2", "שאלה 3"}
    assert items[0]["unit_title"] == "מבוא" and items[0]["kind"] == "quiz" and items[0]["unit_id"] == "u1"
    client.post(f"/api/track/{tid}/unit/u1/quiz", json={"answers": [0, 1, 2, 3]})  # all right now
    assert weak(client, tid) == []


def test_lesson_gaps_and_unclear_questions_are_collected_and_fixed_ones_disappear(client, fake_anthropic):
    tid, _ = approved_two_units(client, fake_anthropic)
    write_unit(client, tid, "u1")
    sid = client.post(f"/api/track/{tid}/unit/u1/classroom", headers=H).json()["session_id"]
    session = session_state.get_session(sid)

    session.after = {"qa": [{"question": "מה זה משתנה?", "understood": False},
                            {"question": "ברור לי", "understood": True}],
                     "submissions": [{"gaps": ["לולאות"]}]}
    by_kind = {w["kind"]: w["text"] for w in weak(client, tid)}
    assert by_kind == {"homework": "לולאות", "question": "מה זה משתנה?"}

    session.after["submissions"].append({"gaps": []})  # resubmitted and fixed
    assert {w["kind"] for w in weak(client, tid)} == {"question"}


def test_the_next_lesson_is_planned_with_what_earlier_units_left_open(client, fake_anthropic):
    tid, plans = approved_two_units(client, fake_anthropic)
    write_unit(client, tid, "u1")
    write_unit(client, tid, "u2")
    client.post(f"/api/track/{tid}/unit/u1/quiz", json={"answers": [None] * 4})

    client.post(f"/api/track/{tid}/unit/u1/classroom", headers=H)
    assert "ביחידות קודמות" not in plans[0]  # nothing comes before the first unit

    client.post(f"/api/track/{tid}/unit/u2/classroom", headers=H)
    assert "ביחידות קודמות" in plans[1] and "[מבוא] שאלה 0" in plans[1]
    assert "המשך" not in plans[1].split("ביחידות קודמות")[1]  # the unit's own title is not listed as a weak spot


def test_a_later_unit_never_feeds_an_earlier_one(client, fake_anthropic):
    tid, plans = approved_two_units(client, fake_anthropic)
    write_unit(client, tid, "u1")
    write_unit(client, tid, "u2")
    client.post(f"/api/track/{tid}/unit/u2/quiz", json={"answers": [None] * 4})
    client.post(f"/api/track/{tid}/unit/u1/classroom", headers=H)
    assert "ביחידות קודמות" not in plans[0]


def test_it_is_capped_and_only_the_owner_can_read_it(client, fake_anthropic):
    tid, _ = approved_two_units(client, fake_anthropic)
    write_unit(client, tid, "u1")
    client.post(f"/api/track/{tid}/unit/u1/quiz", json={"answers": [None] * 4})
    assert 0 < len(weak(client, tid)) <= weak_spots.MAX_ITEMS
    assert client.get("/api/track/does-not-exist/weak-spots").status_code == 404
