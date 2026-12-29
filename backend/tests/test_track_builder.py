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


# ---- depth, and a reviewer that only gives an opinion --------------------------------

def advisory(*remarks_by_round):
    """A reviewer of the coverage kind: says what it says each round, and counts the rounds."""
    rounds = iter(remarks_by_round)
    review = lambda track, ctx: list(next(rounds, remarks_by_round[-1]))  # noqa: E731
    review.advisory = True
    return review


def test_units_are_written_at_the_depth_the_student_asked_for():
    from track_builder import apply_required_depth
    t = track_from_dict(track_json())  # the builder's own choice: "practical"
    assert t.courses[0].units[0].depth == "practical"
    apply_required_depth(t, BuildContext(goal="ל", sub_topics=[], scope={"total_minutes": 35, "depth": "expert"}))
    assert t.courses[0].units[0].depth == "expert"
    apply_required_depth(t, BuildContext(goal="ל", sub_topics=[], scope={"total_minutes": 35}))  # none asked: untouched
    assert t.courses[0].units[0].depth == "expert"


def test_build_track_applies_the_requested_depth(fake_anthropic):
    fake_anthropic([builder(json.dumps(track_json()))])
    t = build_track(BuildContext(goal="ל", sub_topics=["מבוא"], scope={"total_minutes": 35, "depth": "expert"}, sources=SRC))
    assert [u.depth for c in t.courses for u in c.units] == ["expert"]


def test_the_coverage_reviewer_is_advisory_and_timing_and_links_are_not():
    from track_builder import review_coverage
    assert review_coverage.advisory is True
    assert not getattr(review_timing, "advisory", False)
    assert not getattr(make_link_reviewer(lambda u: True), "advisory", False)


def test_remarks_that_never_go_away_are_returned_with_the_track_not_instead_of_it(fake_anthropic):
    client = fake_anthropic([builder(*[json.dumps(track_json())] * 3)])
    t = build_reviewed_track(ctx(35), [review_timing, advisory(["יחידה u1 צפופה מדי"])])
    assert t.notes == ["יחידה u1 צפופה מדי"] and t.minutes == 35
    assert len([c for c in client.messages.calls if "בונה מסלולי" in c["system"]]) == 3  # it did try three times


def test_remarks_that_are_fixed_leave_no_notes(fake_anthropic):
    client = fake_anthropic([builder(*[json.dumps(track_json())] * 3)])
    t = build_reviewed_track(ctx(35), [review_timing, advisory(["צפוף"], [])])
    assert t.notes == []
    assert len([c for c in client.messages.calls if "בונה מסלולי" in c["system"]]) == 2


def test_a_broken_rule_still_stops_the_build_whatever_the_advisory_reviewer_says(fake_anthropic):
    fake_anthropic([builder(*[json.dumps(track_json(minutes=90))] * 3)])
    with pytest.raises(TrackBuildError) as e:
        build_reviewed_track(ctx(35), [review_timing, advisory([])])
    assert any("ארוך" in i for i in e.value.issues)


def test_a_rule_broken_in_the_last_round_is_not_hidden_by_notes(fake_anthropic):
    fake_anthropic([builder(json.dumps(track_json()), json.dumps(track_json()), json.dumps(track_json(minutes=90)))])
    with pytest.raises(TrackBuildError):
        build_reviewed_track(ctx(35), [review_timing, advisory(["צפוף"])])
