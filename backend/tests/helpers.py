"""Shared builders for tests that need a valid track and a syllabus flow
walked up to a given step."""

from domain.curriculum import Component, ComponentKind as K, Course, Source, Track, Unit
from domain.phases.syllabus import SyllabusState as S

ORDER = [S.SCOPING, S.RESEARCHING_SOURCES, S.BUILDING_SYLLABUS, S.AWAITING_APPROVAL,
         S.DEFINING_PROJECT, S.BUILDING_PRESENTATIONS, S.READY]


def valid_track():
    u = Unit(id="u1", title="מבוא", goal="להבין")
    u.add(Component(K.READING, "קריאה", Source.WEB, url="https://x.y", minutes=20))
    u.add(Component(K.QUIZ, "בוחן", minutes=5))
    u.add(Component(K.DISCUSSION, "דיון", topic="מבוא", minutes=10))
    return Track("t", "מסלול", [Course("c", "קורס", [u])])


def walk(flow, upto):
    """Fill in what each step needs and move forward until `upto` is entered."""
    for target in ORDER:
        if target is S.SCOPING:
            flow.goal, flow.sub_topics = "ללמוד", ["a"]
        elif target is S.RESEARCHING_SOURCES:
            flow.scope = {"depth": "practical", "minutes_per_week": 120}
        elif target is S.BUILDING_SYLLABUS:
            flow.sources = [{"url": "https://x.y"}]
        elif target is S.AWAITING_APPROVAL:
            flow.track = valid_track()
        elif target is S.DEFINING_PROJECT:
            flow.approve()
        elif target is S.BUILDING_PRESENTATIONS:
            flow.project = {"title": "פרויקט", "stages": []}
        flow.transition_to(target)
        if target is upto:
            return
