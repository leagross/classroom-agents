"""The progress dashboard: grades, open gaps, and the lesson list for a student with no lessons yet."""

import contextlib
import json
from types import SimpleNamespace

import db
import track_service
from routers import sessions as sessions_router
from tests.test_orchestrator_pipeline import PLAN
from tests.test_weak_spots import approved_two_units, client, write_unit  # noqa: F401

SIGNED_IN = SimpleNamespace(session={"user": {"email": "a@b.c"}})


class FakeEngine:
    """Enough of a SQLAlchemy engine to hand back fixed rows."""

    def __init__(self, rows):
        self.rows = rows

    @contextlib.contextmanager
    def begin(self):
        rows = self.rows
        yield SimpleNamespace(execute=lambda *a, **k: SimpleNamespace(
            mappings=lambda: SimpleNamespace(all=lambda: rows)))


def row(**extra):
    base = {"id": "l1", "topic": "פייתון", "round_count": 3, "created_at": None, "plan": PLAN,
            "activity_index": 2, "awaiting_user": False, "usage": None, "after_lesson": None}
    return {**base, **extra}


def test_a_student_with_no_lessons_gets_an_empty_list_not_an_error(monkeypatch):
    # The usage line used to sit outside the loop, so this raised for anyone who had not started a lesson.
    monkeypatch.setattr(db.connection, "_engine", FakeEngine([]))
    assert db.list_lessons_for_user("a@b.c") == []


def test_usage_and_after_lesson_are_parsed_for_every_row(monkeypatch):
    # As the database hands them over: JSON columns are still text.
    rows = [row(id="a", plan=json.dumps(PLAN), usage=json.dumps({"by_model": {}}),
                after_lesson=json.dumps({"summary": {"grade": 80}})),
            row(id="b", plan=json.dumps(PLAN))]
    monkeypatch.setattr(db.connection, "_engine", FakeEngine(rows))
    first, second = db.list_lessons_for_user("a@b.c")
    assert first["usage"] == {"by_model": {}} and first["after_lesson"]["summary"]["grade"] == 80
    assert second["usage"] is None and second["after_lesson"] is None
    assert isinstance(first["plan"], dict)


def summary(grade, gaps=(), unclear=()):
    return {"summary": {"grade": grade, "practice_solved": True, "gaps": list(gaps), "unclear": list(unclear)}}


def test_grades_average_and_open_gaps(monkeypatch):
    monkeypatch.setattr(db, "list_lessons_for_user", lambda email, limit=20: [
        row(id="new", topic="לולאות", after_lesson=summary(60, gaps=["תנאי עצירה"], unclear=["מה זה range?"])),
        row(id="old", topic="משתנים", after_lesson=summary(100)),
        row(id="none", topic="פונקציות"),  # never reached the summary
    ])
    data = sessions_router.get_dashboard(SIGNED_IN)
    assert data["graded_lessons"] == 2 and data["average_grade"] == 80
    assert data["open_gaps"] == [{"topic": "לולאות", "kind": "homework", "text": "תנאי עצירה"},
                                 {"topic": "לולאות", "kind": "question", "text": "מה זה range?"}]
    by_id = {l["id"]: l for l in data["recent_lessons"]}
    assert by_id["new"]["after"]["grade"] == 60 and by_id["none"]["after"] is None
    assert all("after_lesson" not in l for l in data["recent_lessons"])  # submissions' text stays out of the dashboard


def test_no_grades_means_no_average(monkeypatch):
    monkeypatch.setattr(db, "list_lessons_for_user", lambda email, limit=20: [row()])
    data = sessions_router.get_dashboard(SIGNED_IN)
    assert data["average_grade"] is None and data["graded_lessons"] == 0 and data["open_gaps"] == []


def test_the_dashboard_shows_weak_spots_of_the_students_own_tracks(client, fake_anthropic, monkeypatch):
    tid, _ = approved_two_units(client, fake_anthropic)
    write_unit(client, tid, "u1")
    client.post(f"/api/track/{tid}/unit/u1/quiz", json={"answers": [None] * 4})
    monkeypatch.setattr(db, "list_lessons_for_user", lambda email, limit=20: [])

    assert sessions_router.get_dashboard(SIGNED_IN)["track_weak_spots"] == []  # not this student's track

    track_service.TRACKS[tid].user_email = "a@b.c"
    (entry,) = sessions_router.get_dashboard(SIGNED_IN)["track_weak_spots"]
    assert entry["track_id"] == tid and entry["title"] == "מסלול"
    assert {i["text"] for i in entry["items"]} == {"שאלה 0", "שאלה 1", "שאלה 2", "שאלה 3"}
    assert entry["items"][0]["unit_id"] == "u1"
