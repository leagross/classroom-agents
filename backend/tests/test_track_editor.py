import copy
import json

import pytest
from fastapi.testclient import TestClient

import main
import track_service
from domain.curriculum import CurriculumError
from tests.test_project import ONE_UNIT, drafted, project, two_course_track
from tests.test_project_work import H, review
from tests.test_track_builder import COVERAGE_OK, SRC, builder, track_json
from tests.test_track_service import ANALYSIS, PROFILE
from track_builder import BuildContext, TrackBuildError, track_to_dict
from track_editor import apply_operations, diff, edit_track


def unit_json(uid, title="חדש", minutes=15):
    return {"id": uid, "title": title, "goal": "מטרה", "depth": "practical", "components": [
        {"kind": "reading", "title": "קריאה", "url": "https://good.example/a", "minutes": minutes},
        {"kind": "quiz", "title": "בוחן", "minutes": 5},
        {"kind": "discussion", "title": "דיון", "topic": "נושא", "minutes": 5}]}


def ctx(budget=70):
    return BuildContext(goal="ג", sub_topics=["נ"], scope={"total_minutes": budget}, sources=SRC)


# ---- operations ----

def test_add_after_remove_replace_and_course_ops():
    t = two_course_track()  # c1:[u1], c2:[u2]
    apply_operations(t, [
        {"op": "add_unit", "course_id": "c1", "after_unit_id": "u1", "unit": unit_json("u3")},
        {"op": "add_unit", "course_id": "c1", "after_unit_id": None, "unit": unit_json("u0")},
    ])
    assert [u.id for u in t.courses[0].units] == ["u0", "u1", "u3"]
    apply_operations(t, [{"op": "remove_unit", "unit_id": "u3"},
                         {"op": "replace_unit", "unit_id": "u2", "unit": unit_json("ignored", "אחר")}])
    assert [u.id for u in t.courses[0].units] == ["u0", "u1"]
    assert t.courses[1].units[0].id == "u2" and t.courses[1].units[0].title == "אחר"  # id kept
    t.requires = {"c2": ["c1"]}
    apply_operations(t, [{"op": "remove_course", "course_id": "c1"}])
    assert [c.id for c in t.courses] == ["c2"] and t.requires == {}


@pytest.mark.parametrize("ops", [
    [{"op": "remove_unit", "unit_id": "nope"}],
    [{"op": "add_unit", "course_id": "zz", "after_unit_id": None, "unit": unit_json("x")}],
    [{"op": "add_unit", "course_id": "c1", "after_unit_id": "u2", "unit": unit_json("x")}],  # u2 is in c2
    [{"op": "explode"}],
    [],
])
def test_bad_operations_raise(ops):
    with pytest.raises(CurriculumError):
        apply_operations(two_course_track(), ops)


def test_duplicate_unit_id_is_refused_across_courses():
    t = two_course_track()
    apply_operations(t, [{"op": "add_unit", "course_id": "c1", "after_unit_id": None, "unit": unit_json("u2")}])
    with pytest.raises(CurriculumError, match="unique"):
        t.validate()


def test_diff_is_read_from_the_tracks():
    before = two_course_track()
    after = copy.deepcopy(before)
    apply_operations(after, [{"op": "remove_unit", "unit_id": "u1"},
                             {"op": "replace_unit", "unit_id": "u2", "unit": unit_json("u2", "שונה")},
                             {"op": "add_unit", "course_id": "c2", "after_unit_id": "u2", "unit": unit_json("u9", "חדש")}])
    assert diff(before, after) == (["חדש"], ["מבוא"], ["שונה"], 0)


# ---- the loop ----

def editor(*replies):
    it = iter(replies)
    return (lambda s, p: "עורך מסלולי" in s, lambda p: next(it))


def ops_reply(*ops, summary="עודכן"):
    return json.dumps({"summary": summary, "operations": list(ops)})


def test_untouched_units_are_identical_after_an_edit(fake_anthropic):
    t = two_course_track()
    before = copy.deepcopy(track_to_dict(t))
    fake_anthropic([editor(ops_reply({"op": "add_unit", "course_id": "c2", "after_unit_id": "u2",
                                      "unit": unit_json("u3", "נושא חדש", 25)}))])
    res = edit_track(ctx(70 + 35), t, "הוסף נושא", reviewers=[])
    after = track_to_dict(res.track)
    assert after["courses"][0] == before["courses"][0]  # course 1 untouched, byte for byte
    assert res.added == ["נושא חדש"] and res.unchanged_units == 2
    assert res.track.version == t.version + 1
    assert track_to_dict(t) == before  # the original object was not mutated


def test_original_survives_when_rounds_run_out(fake_anthropic):
    t = two_course_track()
    before = copy.deepcopy(track_to_dict(t))
    huge = unit_json("u3", "ענק", 5000)
    fake_anthropic([editor(*[ops_reply({"op": "add_unit", "course_id": "c2", "after_unit_id": None, "unit": huge})] * 3)])
    from track_builder import review_timing
    with pytest.raises(TrackBuildError):
        edit_track(ctx(70), t, "x", reviewers=[review_timing])
    assert track_to_dict(t) == before


def test_invalid_operations_are_fed_back_and_retried(fake_anthropic):
    t = two_course_track()
    c = fake_anthropic([editor(ops_reply({"op": "remove_unit", "unit_id": "ghost"}),
                               ops_reply({"op": "add_unit", "course_id": "c1", "after_unit_id": None, "unit": unit_json("u5", "חדש")}))])
    res = edit_track(ctx(35), t, "הוסף", reviewers=[])
    assert res.added == ["חדש"]
    assert "ghost" in str(c.messages.calls[1]["messages"])


# ---- through the API ----

@pytest.fixture
def client():
    track_service.TRACKS.clear()
    return TestClient(main.app)


def approved_with_project(client, fake_anthropic):
    tid = drafted(client, fake_anthropic, json.dumps(project(ONE_UNIT)))
    client.post(f"/api/track/{tid}/approve")
    client.post(f"/api/track/{tid}/project", headers=H, json={})
    client.post(f"/api/track/{tid}/project/approve")
    return tid


def test_edit_after_project_keeps_a_project_that_still_fits_and_reapproval_works(client, fake_anthropic):
    tid = approved_with_project(client, fake_anthropic)
    extra = unit_json("u7", "נוסף", 5)  # 15 minutes
    fake_anthropic([editor(ops_reply({"op": "add_unit", "course_id": "c1", "after_unit_id": "u1", "unit": extra},
                                      {"op": "replace_unit", "unit_id": "u1", "unit": unit_json("u1", "מבוא", 10)})),
                    COVERAGE_OK])
    r = client.post(f"/api/track/{tid}/edit", headers=H, json={"feedback": "הוסף"}).json()
    assert r["state"] == "awaiting_approval" and not r["approved"]
    assert r["project"]["title"] == "אפליקציה" and r["last_edit"]["project_reset"] is False
    client.post(f"/api/track/{tid}/approve")
    done = client.post(f"/api/track/{tid}/project/approve").json()
    assert done["state"] == "building_presentations"


def test_edit_that_breaks_the_project_drops_it_and_says_so(client, fake_anthropic):
    tid = approved_with_project(client, fake_anthropic)
    fake_anthropic([editor(ops_reply({"op": "add_unit", "course_id": "c1", "after_unit_id": "u1", "unit": unit_json("u7", "נוסף", 5)},
                                      {"op": "remove_unit", "unit_id": "u1"},
                                      {"op": "add_unit", "course_id": "c1", "after_unit_id": None, "unit": unit_json("u8", "מבוא ב", 10)})),
                    COVERAGE_OK])
    r = client.post(f"/api/track/{tid}/edit", headers=H, json={"feedback": "החלף"}).json()
    assert r["project"] == {} and r["last_edit"]["project_reset"] is True


def test_edit_refused_once_work_started(client, fake_anthropic):
    tid = approved_with_project(client, fake_anthropic)
    client.post(f"/api/track/{tid}/project/start")
    r = client.post(f"/api/track/{tid}/edit", headers=H, json={"feedback": "x"})
    assert r.status_code == 409 and "התחלת לעבוד" in r.text


def test_failed_edit_leaves_the_record_as_it_was(client, fake_anthropic):
    tid = approved_with_project(client, fake_anthropic)
    before = client.get(f"/api/track/{tid}").json()
    bad = ops_reply({"op": "remove_unit", "unit_id": "ghost"})
    fake_anthropic([editor(bad, bad, bad, bad, bad, bad)])
    r = client.post(f"/api/track/{tid}/edit", headers=H, json={"feedback": "x"})
    assert r.status_code == 502
    after = client.get(f"/api/track/{tid}").json()
    # The attempts that failed still cost the student tokens, and the record says so.
    assert after.pop("usage")["calls"] > before.pop("usage")["calls"]
    assert after == before


def test_edit_discards_content_written_for_changed_units_only(client, fake_anthropic):
    tid = approved_with_project(client, fake_anthropic)
    rec = track_service.TRACKS[tid]
    rec.content = {"u1": {"stale": True}, "other": {"keep": True}}
    fake_anthropic([editor(ops_reply({"op": "replace_unit", "unit_id": "u1", "unit": unit_json("u1", "מבוא", 10)},
                                      {"op": "add_unit", "course_id": "c1", "after_unit_id": "u1",
                                       "unit": unit_json("u7", "נוסף", 5)})), COVERAGE_OK])
    client.post(f"/api/track/{tid}/edit", headers=H, json={"feedback": "x"})
    assert "u1" not in rec.content and "other" in rec.content
