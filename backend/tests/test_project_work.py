import json

import pytest
from fastapi.testclient import TestClient

import main
import track_service
from domain.project_work import ProjectWork, ProjectWorkError, StageState
from tests.test_project import CHECK_OK, ONE_UNIT, drafted, project
from tests.test_track_builder import COVERAGE_OK, builder, track_json
from tests.test_track_service import ANALYSIS, PROFILE, SRC

H = {"X-Anthropic-Key": "k"}


def two_stage_work():
    return ProjectWork.from_project(project())


def test_first_stage_opens_and_rest_are_locked():
    w = two_stage_work()
    assert [s.state for s in w.stages] == [StageState.OPEN, StageState.LOCKED]
    assert w.current_index == 0


def test_only_the_current_stage_can_be_submitted():
    w = two_stage_work()
    with pytest.raises(ProjectWorkError):
        w.record_review(1, "x", "accepted", "ok", [], [])
    with pytest.raises(ProjectWorkError):
        w.record_review(0, "  ", "accepted", "ok", [], [])
    assert not w.stages[0].attempts  # nothing recorded by the refused calls


def test_accept_opens_next_and_finishes():
    w = two_stage_work()
    w.record_review(0, "a", "accepted", "יפה", ["x"], [])
    assert w.stages[1].state is StageState.OPEN
    w.record_review(1, "b", "accepted", "יפה", ["x"], [])
    assert w.is_done() and w.current_index is None


def test_needs_revision_keeps_stage_open_and_history():
    w = two_stage_work()
    w.record_review(0, "a", "needs_revision", "חסר", [], ["פלט ריצה"])
    w.record_review(0, "a2", "accepted", "יפה", ["פלט"], [])
    assert [a.verdict for a in w.stages[0].attempts] == ["needs_revision", "accepted"]


def test_cannot_accept_with_something_missing():
    with pytest.raises(ProjectWorkError):
        two_stage_work().record_review(0, "a", "accepted", "ok", [], ["חסר"])


def test_round_trip_storage():
    w = two_stage_work()
    w.record_review(0, "a", "accepted", "יפה", ["x"], [])
    assert ProjectWork.from_dict(w.to_dict()).to_dict() == w.to_dict()


# ---- through the API ----

@pytest.fixture
def client():
    track_service.TRACKS.clear()
    return TestClient(main.app)


def review(verdict="accepted", missing=None, feedback="משוב"):
    return json.dumps({"verdict": verdict, "met": ["הוגש סקריפט"], "missing": missing or [], "feedback": feedback})


def ready(client, fake_anthropic, *reviews):
    it = iter(reviews)
    fake_anthropic([ANALYSIS, builder(json.dumps(track_json())), COVERAGE_OK,
                    (lambda s, p: "מתכנן פרויקט" in s, json.dumps(project(ONE_UNIT))), CHECK_OK,
                    (lambda s, p: "בודק הגשות" in s, lambda p: next(it))])
    tid = client.post("/api/track/draft", headers=H, json={"goal": "ללמוד", "profile": PROFILE, "sources": SRC}).json()["id"]
    client.post(f"/api/track/{tid}/approve")
    client.post(f"/api/track/{tid}/project", headers=H, json={})
    return tid


def test_cannot_start_before_project_approved(client, fake_anthropic):
    tid = ready(client, fake_anthropic)
    assert client.post(f"/api/track/{tid}/project/start").status_code == 409


def test_work_flow_revise_then_accept(client, fake_anthropic):
    tid = ready(client, fake_anthropic, review("needs_revision", ["פלט ריצה"]), review("accepted"))
    client.post(f"/api/track/{tid}/project/approve")
    work = client.post(f"/api/track/{tid}/project/start").json()["work"]
    assert work["stages"][0]["state"] == "open"
    url = f"/api/track/{tid}/project/stage/0/submit"
    r = client.post(url, headers=H, json={"text": "print(1)"}).json()
    st = r["work"]["stages"][0]
    assert st["state"] == "open" and st["attempts"][0]["missing"] == ["פלט ריצה"]
    r = client.post(url, headers=H, json={"text": "print(1)\nפלט: 1"}).json()
    assert r["work"]["stages"][0]["state"] == "accepted"
    # starting again keeps progress
    again = client.post(f"/api/track/{tid}/project/start").json()["work"]
    assert again["stages"][0]["state"] == "accepted"
    assert client.post(url, headers=H, json={"text": "x"}).status_code == 409  # no longer current


def test_label_accepted_with_missing_is_downgraded(client, fake_anthropic):
    tid = ready(client, fake_anthropic, review("accepted", ["חסר משהו"]))
    client.post(f"/api/track/{tid}/project/approve"); client.post(f"/api/track/{tid}/project/start")
    r = client.post(f"/api/track/{tid}/project/stage/0/submit", headers=H, json={"text": "x"}).json()
    assert r["work"]["stages"][0]["state"] == "open"


def test_unparseable_review_is_an_error_and_changes_nothing(client, fake_anthropic):
    tid = ready(client, fake_anthropic, "???", "???")
    client.post(f"/api/track/{tid}/project/approve"); client.post(f"/api/track/{tid}/project/start")
    r = client.post(f"/api/track/{tid}/project/stage/0/submit", headers=H, json={"text": "x"})
    assert r.status_code == 502
    assert client.get(f"/api/track/{tid}").json()["work"]["stages"][0]["attempts"] == []
