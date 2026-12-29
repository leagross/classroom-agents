"""When the reviewer still has a remark, a second model proposes ways forward, and the student picks one."""

import json

import pytest
from fastapi.testclient import TestClient

import main
import track_service
from track_advisor import MAX_OPTIONS, clean_option
from tests.test_track_builder import SRC, builder, track_json
from tests.test_track_service import ANALYSIS, PROFILE

H = {"X-Anthropic-Key": "k"}
COMPLAINT = "יחידה u1 מכסה יותר מדי נושאים בקריאה אחת"
OPTIONS = {"diagnosis": "הנושאים רבים מהזמן שהקצית.", "options": [
    {"label": "תיקון נקודתי", "effect": "רק היחידה הצפופה תפוצל.", "instruction": "לפצל את u1 לשתי יחידות"},
    {"label": "להגדיל את התקציב", "effect": "יותר זמן, יותר יחידות.", "instruction": "להוסיף יחידה", "total_minutes": 70},
    {"label": "הכול בקצרה", "effect": "פחות עומק ממה שביקשת.", "instruction": "לקצר", "depth": "basics"},
]}
# The smallest real edit: the same unit, renamed (the editor refuses an empty list of operations).
RENAME_U1 = {"op": "replace_unit", "unit_id": "u1", "unit": {
    "id": "u1", "title": "מבוא מחודש", "goal": "להבין", "depth": "practical", "components": [
        {"kind": "reading", "title": "קריאה", "minutes": 20}, {"kind": "quiz", "title": "בוחן", "minutes": 5},
        {"kind": "discussion", "title": "דיון", "topic": "מבוא", "minutes": 10}]}}
SECOND_UNIT = {"id": "u2", "title": "המשך", "goal": "להמשיך", "depth": "practical", "components": [
    {"kind": "reading", "title": "קריאה", "minutes": 20}, {"kind": "quiz", "title": "בוחן", "minutes": 5},
    {"kind": "discussion", "title": "דיון", "topic": "נושא", "minutes": 10}]}


@pytest.fixture
def client():
    track_service.TRACKS.clear()
    return TestClient(main.app)


class Model:
    """Scripted replies: the coverage reviewer complains while `complain` is set; the editor does what `ops` says."""

    def __init__(self, fake_anthropic, advisor=None, ops=None):
        self.complain, self.ops = True, [RENAME_U1] if ops is None else list(ops)
        advice = json.dumps(OPTIONS) if advisor is None else advisor
        self.client = fake_anthropic([
            ANALYSIS,
            (lambda s, p: "יועץ שמלווה" in s, advice),
            (lambda s, p: "עורך מסלולי לימוד" in s, lambda p: json.dumps({"summary": "בוצע", "operations": self.ops})),
            (lambda s, p: "מבקר כיסוי" in s, lambda p: json.dumps({"issues": [COMPLAINT] if self.complain else []})),
            builder(*[json.dumps(track_json())] * 3),
        ])

    def calls(self, marker):
        return [c for c in self.client.messages.calls if marker in c["system"]]


def draft(client):
    r = client.post("/api/track/draft", headers=H, json={"goal": "ללמוד", "profile": PROFILE, "sources": SRC})
    assert r.status_code == 200, r.text
    return r.json()


def test_a_draft_the_reviewer_still_dislikes_comes_with_options(client, fake_anthropic):
    Model(fake_anthropic)
    body = draft(client)
    assert body["review_notes"] == [COMPLAINT]
    assert body["advice"]["diagnosis"] == OPTIONS["diagnosis"]
    assert [o["label"] for o in body["advice"]["options"]] == ["תיקון נקודתי", "להגדיל את התקציב", "הכול בקצרה"]


def test_a_clean_draft_asks_the_advisor_nothing(client, fake_anthropic):
    model = Model(fake_anthropic)
    model.complain = False
    assert draft(client)["advice"] is None and model.calls("יועץ שמלווה") == []


def test_an_advisor_that_fails_never_breaks_the_draft(client, fake_anthropic):
    Model(fake_anthropic, advisor="לא JSON")
    body = draft(client)
    assert body["advice"] is None and body["review_notes"] == [COMPLAINT]  # the remarks and the free-text box remain


def test_options_that_cannot_be_trusted_are_dropped():
    ok = {"label": "א", "effect": "ב", "instruction": "ג"}
    assert clean_option(ok) == ok
    assert clean_option({**ok, "total_minutes": 90, "depth": "practical"})["total_minutes"] == 90
    for bad in ({**ok, "total_minutes": True}, {**ok, "total_minutes": "90"}, {**ok, "total_minutes": 5},
                {**ok, "total_minutes": 99999}, {**ok, "depth": "genius"}, {"label": "א", "effect": "ב"}, "text", None):
        assert clean_option(bad) is None, bad
    long = clean_option({**ok, "label": "א" * 500, "extra": "ignored"})
    assert len(long["label"]) == 80 and "extra" not in long


def test_at_most_four_options_are_kept(client, fake_anthropic):
    many = {"diagnosis": "x", "options": [{"label": f"ד{i}", "effect": "e", "instruction": "i"} for i in range(9)]}
    Model(fake_anthropic, advisor=json.dumps(many))
    assert len(draft(client)["advice"]["options"]) == MAX_OPTIONS


def test_a_pinpoint_option_runs_the_editor_with_its_instruction(client, fake_anthropic):
    model = Model(fake_anthropic)
    tid = draft(client)["id"]
    model.complain = False  # the edit satisfies the reviewer
    r = client.post(f"/api/track/{tid}/advice/0", headers=H)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["advice"] is None and body["review_notes"] == [] and body["state"] == "awaiting_approval"
    assert "לפצל את u1 לשתי יחידות" in str(model.calls("עורך מסלולי לימוד")[0]["messages"])
    assert body["profile"]["time_budget_minutes"] == 35  # nothing but the plan changed


def test_a_bigger_budget_is_used_by_the_edit_and_kept(client, fake_anthropic):
    model = Model(fake_anthropic, ops=[{"op": "add_unit", "course_id": "c1", "after_unit_id": "u1", "unit": SECOND_UNIT}])
    tid = draft(client)["id"]
    model.complain = False
    body = client.post(f"/api/track/{tid}/advice/1", headers=H).json()
    assert body["track"]["minutes"] == 70 and body["profile"]["time_budget_minutes"] == 70
    assert body["scope"]["total_minutes"] == 70
    assert "70" in str(model.calls("עורך מסלולי לימוד")[0]["messages"])  # the editor was told the new budget


def test_a_lower_depth_applies_to_the_plan_and_every_unit(client, fake_anthropic):
    model = Model(fake_anthropic)
    tid = draft(client)["id"]
    model.complain = False
    body = client.post(f"/api/track/{tid}/advice/2", headers=H).json()
    assert body["profile"]["target_depth"] == "basics" and body["scope"]["depth"] == "basics"
    assert {u["depth"] for c in body["track"]["courses"] for u in c["units"]} == {"basics"}


def test_a_failed_edit_puts_the_budget_back_and_keeps_the_options(client, fake_anthropic):
    Model(fake_anthropic)  # a bigger budget, but the edit only renames a unit: the plan is far too short for it
    tid = draft(client)["id"]
    r = client.post(f"/api/track/{tid}/advice/1", headers=H)
    assert r.status_code == 502
    after = client.get(f"/api/track/{tid}").json()
    assert after["profile"]["time_budget_minutes"] == 35 and after["scope"]["total_minutes"] == 35
    assert after["advice"] is not None  # the student can pick another


def test_depth_cannot_change_once_units_were_written(client, fake_anthropic):
    Model(fake_anthropic)
    tid = draft(client)["id"]
    track_service.TRACKS[tid].content["u1"] = {"attempts": []}
    r = client.post(f"/api/track/{tid}/advice/2", headers=H)
    assert r.status_code == 409 and "עומק" in r.json()["detail"]


def test_an_option_that_does_not_exist_is_refused(client, fake_anthropic):
    Model(fake_anthropic)
    tid = draft(client)["id"]
    assert client.post(f"/api/track/{tid}/advice/9", headers=H).status_code == 422
    assert client.post(f"/api/track/{tid}/advice/-1", headers=H).status_code == 422
    assert client.post("/api/track/nope/advice/0", headers=H).status_code == 404


def test_an_edit_the_reviewer_still_dislikes_returns_with_new_remarks_and_new_options(client, fake_anthropic):
    model = Model(fake_anthropic)
    tid = draft(client)["id"]  # the reviewer keeps complaining through the edit as well
    r = client.post(f"/api/track/{tid}/advice/0", headers=H)
    assert r.status_code == 200, r.text
    assert r.json()["review_notes"] == [COMPLAINT] and r.json()["advice"] is not None
    assert len(model.calls("יועץ שמלווה")) == 2  # asked again, about the edited plan
