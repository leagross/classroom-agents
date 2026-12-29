"""The shape of what the student studies: Track > Course > Unit > Component.

A track is an ordered path of courses (like a programme of four courses). A
course is a list of units. A unit is one self-contained piece of study made of
components. Components are the extension point: a new kind of thing to do in a
unit is a new ComponentKind and a rule here, and the rest of the model does not
change.

Every unit must carry the same core loop, so no unit is just text:
study material (reading or watching), a short quiz, and a discussion. A small
project is optional per unit. The discussion is pinned to the unit's topic
(see Component.topic), because it is a study tool, not open chat.

Only structure and validation live here. Generating the content, researching
sources and judging quality belong to the agents that build a track; they hand
their result to this model, which refuses to hold something incomplete.
"""

from dataclasses import dataclass, field
from enum import Enum


class CurriculumError(ValueError):
    """The track, course or unit is structurally invalid."""


class ComponentKind(Enum):
    READING = "reading"
    WATCHING = "watching"
    QUIZ = "quiz"
    MINI_PROJECT = "mini_project"
    DISCUSSION = "discussion"


class Source(Enum):
    WEB = "web"  # found by research
    UPLOAD = "upload"  # brought by the student
    GENERATED = "generated"  # written by the system


STUDY_KINDS = {ComponentKind.READING, ComponentKind.WATCHING}
REQUIRED_KINDS = (ComponentKind.QUIZ, ComponentKind.DISCUSSION)
DEPTHS = ("basics", "practical", "expert")


@dataclass
class Component:
    kind: ComponentKind
    title: str
    source: Source = Source.GENERATED
    url: str = ""  # reading/watching from the web
    upload_id: str = ""  # reading from the student's own material
    topic: str = ""  # the subject a discussion is pinned to
    minutes: int = 0

    def validate(self):
        if not self.title.strip():
            raise CurriculumError("component needs a title")
        if self.minutes < 0:
            raise CurriculumError(f"{self.title}: minutes can't be negative")
        if self.kind in STUDY_KINDS and self.source is Source.WEB and not self.url:
            raise CurriculumError(f"{self.title}: a web source needs a link")
        if self.source is Source.UPLOAD and not self.upload_id:
            raise CurriculumError(f"{self.title}: an uploaded source needs its upload id")
        if self.kind is ComponentKind.DISCUSSION and not self.topic.strip():
            raise CurriculumError(f"{self.title}: a discussion must be pinned to a topic")


@dataclass
class Unit:
    id: str
    title: str
    goal: str
    depth: str = "practical"
    components: list = field(default_factory=list)

    @property
    def minutes(self) -> int:
        return sum(c.minutes for c in self.components)

    def kinds(self) -> set:
        return {c.kind for c in self.components}

    def add(self, component: Component) -> None:
        component.validate()
        self.components.append(component)

    def validate(self):
        if not self.id or not self.title.strip() or not self.goal.strip():
            raise CurriculumError("a unit needs an id, a title and a goal")
        if self.depth not in DEPTHS:
            raise CurriculumError(f"{self.title}: unknown depth {self.depth!r}")
        for c in self.components:
            c.validate()
        kinds = self.kinds()
        if not kinds & STUDY_KINDS:
            raise CurriculumError(f"{self.title}: no reading or watching material")
        for required in REQUIRED_KINDS:
            if required not in kinds:
                raise CurriculumError(f"{self.title}: missing {required.value}")


@dataclass
class Course:
    id: str
    title: str
    units: list = field(default_factory=list)

    @property
    def minutes(self) -> int:
        return sum(u.minutes for u in self.units)

    def validate(self):
        if not self.id or not self.title.strip():
            raise CurriculumError("a course needs an id and a title")
        if not self.units:
            raise CurriculumError(f"{self.title}: no units")
        ids = [u.id for u in self.units]
        if len(set(ids)) != len(ids):
            raise CurriculumError(f"{self.title}: duplicate unit ids")
        for u in self.units:
            u.validate()


@dataclass
class Track:
    """Courses in the order they are taken. `requires` maps a course id to the
    course ids that must come before it."""

    id: str
    title: str
    courses: list = field(default_factory=list)
    requires: dict = field(default_factory=dict)
    version: int = 1
    # What an advisory reviewer still raised when the rounds ran out: shown to the student,
    # not part of the plan itself (track_to_dict leaves it out).
    notes: list = field(default_factory=list)

    @property
    def minutes(self) -> int:
        return sum(c.minutes for c in self.courses)

    def validate(self):
        if not self.id or not self.title.strip():
            raise CurriculumError("a track needs an id and a title")
        if not self.courses:
            raise CurriculumError(f"{self.title}: no courses")
        position = {c.id: i for i, c in enumerate(self.courses)}
        if len(position) != len(self.courses):
            raise CurriculumError(f"{self.title}: duplicate course ids")
        for course in self.courses:
            course.validate()
        unit_ids = [u.id for c in self.courses for u in c.units]
        if len(set(unit_ids)) != len(unit_ids):
            # A project stage points at a unit by id, so an id must mean one unit.
            raise CurriculumError(f"{self.title}: unit ids must be unique across the track")
        for course_id, before in self.requires.items():
            if course_id not in position:
                raise CurriculumError(f"requirement for unknown course {course_id!r}")
            for dep in before:
                if dep not in position:
                    raise CurriculumError(f"{course_id!r} requires unknown course {dep!r}")
                if position[dep] >= position[course_id]:
                    raise CurriculumError(f"{course_id!r} comes before {dep!r}, which it requires")

    def revise(self, change) -> None:
        """Apply an update and keep it only if the result is still valid.

        `change` mutates the track. A failed validation restores the previous
        state, so a half-applied edit never survives; a good one bumps the
        version, which is what lets progress be matched to the right edition.
        """
        import copy

        before = copy.deepcopy(self)
        try:
            change(self)
            self.validate()
        except Exception:
            self.__dict__.update(before.__dict__)
            raise
        self.version = before.version + 1
