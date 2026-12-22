"""Stage 2 sub-flow (diagram 2.1-2.7): research the topic and build the
syllabus, the course-spanning project, and the per-lesson presentations."""

from dataclasses import dataclass, field
from enum import Enum

from domain.curriculum import CurriculumError, Track
from domain.state_machine import InvalidStateTransitionError, StateMachine


class SyllabusState(Enum):
    UNDERSTANDING_GOAL = "understanding_goal"  # 2.1: goal, sub-topics, prerequisites
    SCOPING = "scoping"  # 2.2: level, breadth, depth
    RESEARCHING_SOURCES = "researching_sources"  # 2.3: find and filter external sources
    BUILDING_SYLLABUS = "building_syllabus"  # 2.4: order sub-topics into lessons with goals + checkpoints
    AWAITING_APPROVAL = "awaiting_approval"  # 2.5: student reviews/edits the proposed syllabus
    DEFINING_PROJECT = "defining_project"  # 2.6: one project spanning the course, staged per lesson
    BUILDING_PRESENTATIONS = "building_presentations"  # 2.7: slides per lesson (built lazily)
    READY = "ready"


@dataclass
class SyllabusFlow(StateMachine):
    """Each step is only left once it produced what the next one needs, so a
    track can't reach approval without being valid, or be approved without the
    student saying so. Guards run before the state changes."""

    ALLOWED_TRANSITIONS = {
        SyllabusState.UNDERSTANDING_GOAL: {SyllabusState.SCOPING},
        SyllabusState.SCOPING: {SyllabusState.RESEARCHING_SOURCES},
        SyllabusState.RESEARCHING_SOURCES: {SyllabusState.BUILDING_SYLLABUS},
        SyllabusState.BUILDING_SYLLABUS: {SyllabusState.AWAITING_APPROVAL},
        # Rejecting the proposal sends it back to be rebuilt, not forward.
        SyllabusState.AWAITING_APPROVAL: {SyllabusState.BUILDING_SYLLABUS, SyllabusState.DEFINING_PROJECT},
        SyllabusState.DEFINING_PROJECT: {SyllabusState.BUILDING_PRESENTATIONS},
        SyllabusState.BUILDING_PRESENTATIONS: {SyllabusState.READY},
        SyllabusState.READY: set(),
    }

    state: SyllabusState = SyllabusState.UNDERSTANDING_GOAL
    goal: str = ""
    sub_topics: list = field(default_factory=list)
    prerequisites: list = field(default_factory=list)
    scope: dict = field(default_factory=dict)  # {"minutes_per_week", "depth", ...} from 2.2
    sources: list = field(default_factory=list)
    sources_unavailable: bool = False  # research ran but found nothing/was blocked; recorded, not hidden
    track: Track | None = None
    approved: bool = False
    project: dict = field(default_factory=dict)  # 2.6: {"title", "stages": [{"unit_id", "task"}]}
    feedback: str = ""  # the student's reason for rejecting a proposal

    def is_done(self) -> bool:
        return self.state is SyllabusState.READY

    def _missing(self, target) -> str | None:
        """Why `target` can't be entered yet, or None."""
        S = SyllabusState
        if target is S.SCOPING and not (self.goal.strip() and self.sub_topics):
            return "the goal and its sub-topics are not set"
        if target is S.RESEARCHING_SOURCES and not self.scope:
            return "the scope (time, depth) is not set"
        if target is S.BUILDING_SYLLABUS and not (self.sources or self.sources_unavailable):
            return "no sources found and research not marked unavailable"
        if target is S.AWAITING_APPROVAL:
            if self.track is None:
                return "no track was built"
            try:
                self.track.validate()
            except CurriculumError as e:
                return f"the track is invalid: {e}"
        if target is S.DEFINING_PROJECT and not self.approved:
            return "the student has not approved the track"
        if target is S.BUILDING_PRESENTATIONS and not self.project:
            return "the course project is not defined"
        return None

    def transition_to(self, target):
        if not self.can_transition(target):
            return super().transition_to(target)  # raises the standard error
        why = self._missing(target)
        if why:
            raise InvalidStateTransitionError(f"SyllabusFlow: cannot enter {target}: {why}")
        if self.state is SyllabusState.AWAITING_APPROVAL and target is SyllabusState.BUILDING_SYLLABUS:
            self.approved = False
        super().transition_to(target)

    def approve(self) -> None:
        if self.state is not SyllabusState.AWAITING_APPROVAL:
            raise InvalidStateTransitionError("SyllabusFlow: nothing to approve in this state")
        self.approved = True

    def apply_track_edit(self, new_track: Track, feedback: str) -> None:
        """Replace the track with an edited, already-validated one and ask for
        approval again. This is the one move back: a track can be changed after
        it was approved, even after its project was set, and everything
        downstream of the track must then be confirmed again. The project is
        kept here; whether it still fits is the caller's check."""
        if self.state not in (SyllabusState.AWAITING_APPROVAL, SyllabusState.DEFINING_PROJECT,
                              SyllabusState.BUILDING_PRESENTATIONS):
            raise InvalidStateTransitionError(f"SyllabusFlow: the track can't be edited in {self.state}")
        new_track.validate()
        self.track = new_track
        self.feedback = feedback
        self.approved = False
        self.state = SyllabusState.AWAITING_APPROVAL
