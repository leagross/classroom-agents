import json

import pytest

from track_builder import (
    BuildContext, TrackBuildError, build_reviewed_track, build_track, make_link_reviewer,
    review_timing, track_from_dict,
)

SRC = [{"url": "https://good.example/a", "title": "מקור"}]


def track_json(minutes=35, url="https://good.example/a", discussion_topic="מבוא"):
    return {
        "title": "מסלול", "requires": {},
        "courses": [{"id": "c1", "title": "קורס", "units": [{
            "id": "u1", "title": "מבוא", "goal": "להבין", "depth": "practical",
            "components": [
                {"kind": "reading", "title": "קריאה", "url": url, "minutes": minutes - 15},
                {"kind": "quiz", "title": "בוחן", "minutes": 5},
                {"kind": "discussion", "title": "דיון", "topic": discussion_topic, "minutes": 10},
            ]}]}],
    }


def ctx(budget=35):
    return BuildContext(goal="ללמוד", sub_topics=["מבוא"], scope={"total_minutes": budget}, sources=SRC)


def builder(*replies):
    it = iter(replies)
    return (lambda s, p: "בונה מסלולי" in s, lambda p: next(it))


COVERAGE_OK = (lambda s, p: "מבקר כיסוי" in s, json.dumps({"issues": []}))


def test_parse_valid_and_rejects_bad_kind_and_missing_loop():
    assert track_from_dict(track_json()).minutes == 35
    bad = track_json()
    bad["courses"][0]["units"][0]["components"][1]["kind"] = "podcast"
    with pytest.raises(ValueError):
        track_from_dict(bad)
    bad = track_json()
    del bad["courses"][0]["units"][0]["components"][1]
    with pytest.raises(Exception):
        track_from_dict(bad)


def test_builder_retries_unparseable_then_succeeds(fake_anthropic):
    fake_anthropic([builder("not json", json.dumps(track_json()))])
    assert build_track(ctx()).title == "מסלול"


def test_builder_gives_up_after_two_bad_outputs(fake_anthropic):
    fake_anthropic([builder("x", "y")])
    with pytest.raises(TrackBuildError):
        build_track(ctx())


def test_timing_reviewer():
    t = track_from_dict(track_json(minutes=35))
    assert review_timing(t, ctx(35)) == []
    assert "ארוך" in review_timing(t, ctx(20))[0]
    assert "קצר" in review_timing(t, ctx(100))[0]


def test_link_reviewer_blocks_invented_and_dead_links():
    invented = track_from_dict(track_json(url="https://made.up/x"))
    assert make_link_reviewer(lambda u: True)(invented, ctx())
    ok = track_from_dict(track_json())
    assert make_link_reviewer(lambda u: True)(ok, ctx()) == []
    assert "לא נגיש" in make_link_reviewer(lambda u: False)(ok, ctx())[0]


def test_loop_feeds_issues_back_and_returns_fixed_track(fake_anthropic):
    client = fake_anthropic([
        builder(json.dumps(track_json(minutes=90)), json.dumps(track_json(minutes=35))),
        COVERAGE_OK,
    ])
    from track_builder import review_coverage
    t = build_reviewed_track(ctx(35), [review_timing, make_link_reviewer(lambda u: True), review_coverage])
    assert t.minutes == 35
    second_request = [c for c in client.messages.calls if "בונה מסלולי" in c["system"]][1]
    assert "הערות מבקרים" in str(second_request["messages"]) and "ארוך" in str(second_request["messages"])


def test_never_returns_a_track_that_still_has_issues(fake_anthropic):
    fake_anthropic([builder(*[json.dumps(track_json(minutes=90))] * 3)])
    with pytest.raises(TrackBuildError) as e:
        build_reviewed_track(ctx(35), [review_timing])
    assert e.value.issues


def test_unparseable_coverage_reviewer_is_an_error_not_a_pass(fake_anthropic):
    fake_anthropic([builder(json.dumps(track_json())), (lambda s, p: "מבקר כיסוי" in s, "???")])
    with pytest.raises(TrackBuildError, match="כיסוי"):
        build_reviewed_track(ctx(), [make_link_reviewer(lambda u: True),
                                      __import__("track_builder").review_coverage])


def test_outline_shows_components_so_reviewers_can_see_what_is_taught():
    from track_builder import outline
    text = outline(track_from_dict(track_json()))
    assert "reading: קריאה" in text and "quiz: בוחן" in text
    assert "נושא הדיון: מבוא" in text
