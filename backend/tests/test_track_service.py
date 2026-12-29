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


def test_approve_then_edit_flow(client, fake_anthropic):
    import track_editor  # noqa: F401
    body = draft(client, fake_anthropic, json.dumps(track_json())).json()
    tid = body["id"]
    assert client.post(f"/api/track/{tid}/approve").json()["approved"] is True
    # a harmless edit: replace the one unit with a retitled copy of itself
    unit = track_json()["courses"][0]["units"][0]
    unit["title"] = "מבוא מחודש"
    ops = {"summary": "שיניתי שם", "operations": [{"op": "replace_unit", "unit_id": "u1", "unit": unit}]}
    fake_anthropic([(lambda s, p: "עורך מסלולי" in s, json.dumps(ops)), COVERAGE_OK])
    r = client.post(f"/api/track/{tid}/edit", headers={"X-Anthropic-Key": "k"}, json={"feedback": "שנה שם"})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["approved"] is False and out["state"] == "awaiting_approval"
    assert out["track"]["version"] == 2 and out["track"]["courses"][0]["units"][0]["title"] == "מבוא מחודש"
    assert out["last_edit"]["replaced"] == ["מבוא מחודש"] and out["last_edit"]["unchanged_units"] == 0


def test_unknown_track_404_and_empty_reject_422(client):
    assert client.get("/api/track/nope").status_code == 404
    assert client.post("/api/track/nope/edit", json={"feedback": " "}).status_code == 422


def test_record_survives_a_round_trip_through_storage(client, fake_anthropic):
    tid = draft(client, fake_anthropic, json.dumps(track_json())).json()["id"]
    original = track_service.TRACKS[tid]
    restored = track_service.TrackRecord.from_dict(original.to_storage(), None)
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


def upload_track_json(upload_id):
    t = track_json()
    t["courses"][0]["units"][0]["components"][0] = {
        "kind": "reading", "title": "הסיכום שלי", "upload_id": upload_id, "minutes": 20}
    return t


def test_uploads_get_ids_are_shown_to_builder_and_text_stays_out_of_responses(client, fake_anthropic):
    text = "פרק ראשון: מבוא לנושא. " * 80
    seen = {}

    def build_reply(prompt):
        import re
        seen["prompt"] = prompt
        uid = re.search(r"- (\w{8}) \| הסיכום שלי", prompt).group(1)
        return json.dumps(upload_track_json(uid))

    fake_anthropic([ANALYSIS, (lambda s, p: "בונה מסלולי" in s, build_reply), COVERAGE_OK])
    r = client.post("/api/track/draft", headers={"X-Anthropic-Key": "k"}, json={
        "goal": "ללמוד", "profile": PROFILE, "sources": SRC,
        "uploads": [{"title": "הסיכום שלי", "text": text}, {"title": "ריק", "text": "  "}, {"nope": 1}]})
    assert r.status_code == 200, r.text
    body = r.json()
    assert [u["title"] for u in body["uploads"]] == ["הסיכום שלי"]
    assert "text" not in body["uploads"][0] and text not in r.text
    assert "פרק ראשון" in seen["prompt"] and text not in seen["prompt"]  # an excerpt, not the whole file
    comp = body["track"]["courses"][0]["units"][0]["components"][0]
    assert comp["upload_id"] == body["uploads"][0]["id"]
    stored = track_service.TRACKS[body["id"]].to_storage()
    assert stored["uploads"][0]["text"] == text  # the full text is kept for teaching


def test_unknown_upload_id_is_rejected_by_the_reviewer(client, fake_anthropic):
    fake_anthropic([ANALYSIS, builder(*[json.dumps(upload_track_json("ghost"))] * 3), COVERAGE_OK])
    r = client.post("/api/track/draft", headers={"X-Anthropic-Key": "k"},
                    json={"goal": "ללמוד", "profile": PROFILE, "sources": SRC})
    assert r.status_code == 502 and "ghost" in str(r.json()["detail"]["issues"])


def test_upload_caps():
    big = [{"title": str(i), "text": "x" * 300_000} for i in range(15)]
    out = track_service.clean_uploads(big)
    assert len(out) == track_service.MAX_UPLOADS
    assert all(len(u["text"]) == track_service.MAX_UPLOAD_CHARS for u in out)


def test_analysis_tolerates_prose_around_json(fake_anthropic):
    fake_anthropic([(lambda s, p: "מנתח מטרות" in s,
                     'בטח, הנה הניתוח:\n{"sub_topics": ["א", "ב"], "prerequisites": []}\nבהצלחה!')])
    from domain.learner import LearnerProfile
    topics, _ = track_service.analyze_goal("מטרה", LearnerProfile.from_dict({**PROFILE, "topic": "x"}), "k")
    assert topics == ["א", "ב"]


def test_analysis_failure_logs_what_the_model_said(fake_anthropic, caplog):
    fake_anthropic([(lambda s, p: "מנתח מטרות" in s, "אני לא יכול לעזור בזה")])
    from domain.learner import LearnerProfile
    from track_builder import TrackBuildError
    with pytest.raises(TrackBuildError):
        track_service.analyze_goal("מטרה", LearnerProfile.from_dict({**PROFILE, "topic": "x"}), "k")
    assert any("אני לא יכול לעזור" in getattr(r, "raw", "") for r in caplog.records)


def test_a_draft_the_coverage_reviewer_still_dislikes_is_returned_with_its_remarks(client, fake_anthropic):
    complaint = "יחידה u1 מכסה יותר מדי נושאים בקריאה אחת"
    fake_anthropic([ANALYSIS, builder(*[json.dumps(track_json())] * 3),
                    (lambda s, p: "מבקר כיסוי" in s, json.dumps({"issues": [complaint]}))])
    r = client.post("/api/track/draft", headers={"X-Anthropic-Key": "k"},
                    json={"goal": "ללמוד", "profile": PROFILE, "sources": SRC})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["state"] == "awaiting_approval" and body["review_notes"] == [complaint]
    restored = track_service.TrackRecord.from_dict(track_service.TRACKS[body["id"]].to_storage(), None)
    assert restored.review_notes == [complaint]  # still there after the plan is stored and read back


def test_a_clean_draft_has_no_remarks(client, fake_anthropic):
    assert draft(client, fake_anthropic, json.dumps(track_json())).json()["review_notes"] == []
