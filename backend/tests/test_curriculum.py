import pytest

from domain.curriculum import (
    Component, ComponentKind as K, Course, CurriculumError, Source, Track, Unit,
)


def good_unit(uid="u1"):
    u = Unit(id=uid, title="מבוא", goal="להבין")
    u.add(Component(K.READING, "קריאה", Source.WEB, url="https://x.y", minutes=20))
    u.add(Component(K.QUIZ, "בוחן", minutes=5))
    u.add(Component(K.DISCUSSION, "דיון", topic="מבוא", minutes=10))
    return u


def good_track():
    a = Course("a", "קורס א", [good_unit("a1")])
    b = Course("b", "קורס ב", [good_unit("b1")])
    return Track("t", "מסלול", [a, b], {"b": ["a"]})


def test_valid_track_and_minutes():
    t = good_track()
    t.validate()
    assert t.minutes == 70


@pytest.mark.parametrize("drop", [K.QUIZ, K.DISCUSSION, K.READING])
def test_unit_requires_core_loop(drop):
    u = good_unit()
    u.components = [c for c in u.components if c.kind is not drop]
    with pytest.raises(CurriculumError):
        u.validate()


def test_watching_satisfies_study_requirement():
    u = good_unit()
    u.components[0] = Component(K.WATCHING, "סרטון", Source.WEB, url="https://v")
    u.validate()


def test_discussion_must_be_pinned_and_web_needs_link():
    with pytest.raises(CurriculumError):
        Component(K.DISCUSSION, "דיון").validate()
    with pytest.raises(CurriculumError):
        Component(K.READING, "r", Source.WEB).validate()
    with pytest.raises(CurriculumError):
        Component(K.READING, "r", Source.UPLOAD).validate()


def test_course_order_must_respect_requirements():
    t = good_track()
    t.requires = {"a": ["b"]}
    with pytest.raises(CurriculumError):
        t.validate()


def test_revise_bumps_version_and_rolls_back_on_failure():
    t = good_track()
    t.revise(lambda tr: tr.courses[0].units[0].add(Component(K.MINI_PROJECT, "פרויקטון", minutes=30)))
    assert t.version == 2 and t.minutes == 100

    def bad(tr):
        tr.courses[0].units.clear()

    with pytest.raises(CurriculumError):
        t.revise(bad)
    assert t.version == 2 and len(t.courses[0].units) == 1
