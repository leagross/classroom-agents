"""A track unit opens in the live classroom, planned from what the student did in it."""

import json

import session_state
from tests.test_unit_content import H, Script, approved_track, client  # noqa: F401

PLAN = {"goals": ["מ"], "homework": "", "presentation": False, "activities": [
    {"stage": "understanding", "title": "חזרה", "summary": "ס", "checkpoint_question": "למה?"}]}


def ready_unit(client, fake_anthropic):
    tid = approved_track(client, fake_anthropic)
    plans = []

    def plan(prompt):
        plans.append(prompt)
        return json.dumps(PLAN)

    fake_anthropic(Script().rules() + [(lambda s, p: "מתכנן מערכי שיעור" in s, plan)])
    unit_id = client.get(f"/api/track/{tid}").json()["track"]["courses"][0]["units"][0]["id"]
    base = f"/api/track/{tid}/unit/{unit_id}"
    return tid, base, plans


def test_the_classroom_needs_the_units_material_first(client, fake_anthropic):
    _, base, plans = ready_unit(client, fake_anthropic)
    assert client.post(f"{base}/classroom", headers=H).status_code == 409
    assert plans == []


def test_the_plan_is_built_from_the_unit_and_the_missed_questions(client, fake_anthropic):
    tid, base, plans = ready_unit(client, fake_anthropic)
    unit = client.post(f"{base}/content", headers=H).json()
    client.post(f"{base}/quiz", json={"answers": [None] * len(unit["quiz"])})  # all wrong
    before = client.get(f"/api/track/{tid}").json()["usage"]["calls"]

    r = client.post(f"{base}/classroom", headers=H)
    assert r.status_code == 200, r.text
    assert unit["goal"] in plans[0] and "טקסט מספר" in plans[0]
    assert unit["quiz"][0]["question"] in plans[0]
    session = client.get(f"/api/session/{r.json()['session_id']}").json()
    assert session["plan"]["activities"][0]["title"] == "חזרה" and session["topic"] == unit["title"]
    assert client.get(f"/api/track/{tid}").json()["usage"]["calls"] == before + 1  # planning is paid for


def test_coming_back_reuses_the_session_and_a_lost_one_is_replaced(client, fake_anthropic):
    _, base, plans = ready_unit(client, fake_anthropic)
    client.post(f"{base}/content", headers=H)
    first = client.post(f"{base}/classroom", headers=H).json()["session_id"]
    assert client.post(f"{base}/classroom", headers=H).json()["session_id"] == first
    assert len(plans) == 1
    session_state.delete_session(first)
    assert client.post(f"{base}/classroom", headers=H).json()["session_id"] != first
    assert len(plans) == 2
