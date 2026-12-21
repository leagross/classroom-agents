import pytest

from domain.curriculum import Course, Track
from domain.phases.syllabus import SyllabusFlow, SyllabusState as S
from domain.state_machine import InvalidStateTransitionError
from tests.helpers import valid_track, walk


def fresh():
    return SyllabusFlow()


def test_cannot_scope_without_goal_and_subtopics():
    f = fresh()
    with pytest.raises(InvalidStateTransitionError):
        f.transition_to(S.SCOPING)
    assert f.state is S.UNDERSTANDING_GOAL  # guard raised before mutating


def test_cannot_research_without_scope():
    f = fresh()
    walk(f, S.SCOPING)
    with pytest.raises(InvalidStateTransitionError):
        f.transition_to(S.RESEARCHING_SOURCES)


def test_no_sources_blocks_building_unless_recorded_unavailable():
    f = fresh()
    walk(f, S.RESEARCHING_SOURCES)
    f.sources = []
    with pytest.raises(InvalidStateTransitionError):
        f.transition_to(S.BUILDING_SYLLABUS)
    f.sources_unavailable = True
    f.transition_to(S.BUILDING_SYLLABUS)


def test_missing_or_invalid_track_cannot_be_proposed():
    f = fresh()
    walk(f, S.BUILDING_SYLLABUS)
    with pytest.raises(InvalidStateTransitionError, match="no track"):
        f.transition_to(S.AWAITING_APPROVAL)
    f.track = Track("t", "x", [Course("c", "c", [])])
    with pytest.raises(InvalidStateTransitionError, match="invalid"):
        f.transition_to(S.AWAITING_APPROVAL)
    f.track = valid_track()
    f.transition_to(S.AWAITING_APPROVAL)


def test_no_project_stage_without_approval():
    f = fresh()
    walk(f, S.AWAITING_APPROVAL)
    with pytest.raises(InvalidStateTransitionError, match="approved"):
        f.transition_to(S.DEFINING_PROJECT)
    f.approve()
    f.transition_to(S.DEFINING_PROJECT)


def test_reject_goes_back_clears_approval_and_keeps_reason():
    f = fresh()
    walk(f, S.AWAITING_APPROVAL)
    f.approve()
    f.reject("קצר מדי")
    assert f.state is S.BUILDING_SYLLABUS
    assert not f.approved and f.feedback == "קצר מדי"
    f.transition_to(S.AWAITING_APPROVAL)
    with pytest.raises(InvalidStateTransitionError):
        f.transition_to(S.DEFINING_PROJECT)  # old approval doesn't carry over


def test_approve_and_reject_only_while_awaiting():
    f = fresh()
    with pytest.raises(InvalidStateTransitionError):
        f.approve()
    with pytest.raises(InvalidStateTransitionError):
        f.reject("x")


def test_full_walk_ends_ready():
    f = fresh()
    walk(f, S.READY)
    assert f.is_done()
