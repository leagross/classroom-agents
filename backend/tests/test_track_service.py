import json

import pytest
from fastapi.testclient import TestClient

import main
import track_service
from tests.test_track_builder import COVERAGE_OK, SRC, builder, track_json

PROFILE = {"time_budget_minutes": 35, "target_depth": "practical", "starting_level": "beginner",
           "level_source": "stated"}
ANALYSIS = (lambda s, p: "מנתח מטרות" in s,
            json.dumps({"sub_topics": ["מבוא"], "prerequisites": []}))


@pytest.fixture(autouse=True)
def offline_reviewers(monkeypatch):
    """The real link check would go to the network; use a checker that says yes."""
    import track_builder as tb

    monkeypatch.setattr(tb, "default_reviewers",
                        lambda: [tb.review_timing, tb.make_link_reviewer(lambda u: True), tb.review_coverage])


@pytest.fixture
def client():
    track_service.TRACKS.clear()
    return TestClient(main.app)


def draft(client, fake_anthropic, *replies, sources=SRC):
    fake_anthropic([ANALYSIS, builder(*replies), COVERAGE_OK])
    return client.post("/api/track/draft", headers={"X-Anthropic-Key": "k"},
                       json={"goal": "ללמוד", "profile": PROFILE, "sources": sources})


def test_draft_stops_at_approval_with_a_valid_track(client, fake_anthropic):
    r = draft(client, fake_anthropic, json.dumps(track_json()))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["state"] == "awaiting_approval" and body["track"]["minutes"] == 35
    assert body["scope"]["total_minutes"] == 35


def test_intake_gate_applies(client, fake_anthropic):
    fake_anthropic([])
    r = client.post("/api/track/draft", headers={"X-Anthropic-Key": "k"}, json={"goal": "x", "profile": {}})
    assert r.status_code == 422


def test_failed_build_is_502_with_issues_and_nothing_stored(client, fake_anthropic):
    r = draft(client, fake_anthropic, *[json.dumps(track_json(minutes=300))] * 3)
    assert r.status_code == 502
    assert r.json()["detail"]["issues"]
    assert not track_service.TRACKS


def test_approve_then_reject_flow(client, fake_anthropic):
    body = draft(client, fake_anthropic, json.dumps(track_json()), json.dumps(track_json())).json()
    tid = body["id"]
    assert client.post(f"/api/track/{tid}/approve").json()["approved"] is True
    r = client.post(f"/api/track/{tid}/reject", headers={"X-Anthropic-Key": "k"},
                    json={"feedback": "יותר מעשי"})
    assert r.status_code == 200 and r.json()["approved"] is False
    assert r.json()["state"] == "awaiting_approval" and r.json()["feedback"] == "יותר מעשי"


def test_unknown_track_404_and_empty_reject_422(client):
    assert client.get("/api/track/nope").status_code == 404
    assert client.post("/api/track/nope/reject", json={"feedback": " "}).status_code == 422


def test_record_survives_a_round_trip_through_storage(client, fake_anthropic):
    tid = draft(client, fake_anthropic, json.dumps(track_json())).json()["id"]
    original = track_service.TRACKS[tid]
    restored = track_service.TrackRecord.from_dict(original.to_dict(), None)
    assert restored.to_dict() == original.to_dict()


def test_analyze_then_draft_with_given_sub_topics_skips_second_analysis(client, fake_anthropic):
    c = fake_anthropic([ANALYSIS])
    r = client.post("/api/track/analyze", headers={"X-Anthropic-Key": "k"},
                    json={"goal": "ללמוד", "profile": PROFILE})
    assert r.json() == {"sub_topics": ["מבוא"], "prerequisites": []}

    c = fake_anthropic([ANALYSIS, builder(json.dumps(track_json())), COVERAGE_OK])
    r = client.post("/api/track/draft", headers={"X-Anthropic-Key": "k"},
                    json={"goal": "ללמוד", "profile": PROFILE, "sub_topics": ["מבוא", "  "], "sources": SRC})
    assert r.status_code == 200 and r.json()["sub_topics"] == ["מבוא"]
    assert not any("מנתח מטרות" in call["system"] for call in c.messages.calls)


def test_analyze_respects_intake_gate(client, fake_anthropic):
    fake_anthropic([])
    assert client.post("/api/track/analyze", headers={"X-Anthropic-Key": "k"},
                       json={"goal": "x", "profile": {}}).status_code == 422
