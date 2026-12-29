"""A lesson that is not in memory (after a restart or a deploy) is read back from the database."""

import contextlib
import json
from types import SimpleNamespace

import db
import session_state
from agents import POOL
from tests.test_orchestrator_pipeline import PLAN
from usage import Usage


class FakeEngine:
    """A SQLAlchemy engine that answers every query with the same row, as the database would hand it over."""

    def __init__(self, row, messages=()):
        self.row, self.messages = row, list(messages)

    @contextlib.contextmanager
    def begin(self):
        row, messages = self.row, self.messages
        mappings = SimpleNamespace(first=lambda: row, all=lambda: messages)
        yield SimpleNamespace(execute=lambda *a, **k: SimpleNamespace(mappings=lambda: mappings))


def stored_row(**extra):
    usage = Usage()
    usage.record("claude-sonnet-5-5", 1000, 200, kind="מערך שיעור")
    return {
        "topic": "אלגברה", "pool_keys": ",".join(a.key for a in POOL[:2]), "round_count": 2, "pool_turn_index": 1,
        "next_jester_round": 4, "plan": json.dumps(PLAN), "activity_index": 1, "autonomous_turns_used": 0,
        "awaiting_user": True, "teacher_mode": "awaiting_answer", "resume_mode": None, "homework_delivered": False,
        "syllabus_id": None, "syllabus_lesson_index": None,
        "usage": json.dumps(usage.to_dict()),  # JSON columns are text when the database hands them over
        "after_lesson": json.dumps({"phase": "questions", "state": "open", "qa": [], "current": None}),
        **extra,
    }


def test_a_lesson_with_recorded_cost_loads_after_a_restart(monkeypatch):
    session_state.SESSIONS.pop("L1", None)
    monkeypatch.setattr(db.connection, "_engine", FakeEngine(stored_row()))
    session = session_state.get_session("L1")
    assert session.topic == "אלגברה" and session.lesson.activity_index == 1
    assert session.usage.input_tokens == 1000 and session.usage.calls == 1  # the cost so far came back too
    assert session.after["phase"] == "questions"
    session_state.SESSIONS.pop("L1", None)


def test_a_lesson_saved_before_cost_was_tracked_still_loads(monkeypatch):
    session_state.SESSIONS.pop("L2", None)
    monkeypatch.setattr(db.connection, "_engine", FakeEngine(stored_row(usage=None, after_lesson=None)))
    session = session_state.get_session("L2")
    assert session.usage.calls == 0 and session.after is None
    session_state.SESSIONS.pop("L2", None)


def test_unreadable_stored_usage_never_costs_the_student_the_lesson():
    assert Usage.from_dict("not json").calls == 0
    assert Usage.from_dict('["a list"]').calls == 0
    assert Usage.from_dict(json.dumps({"by_model": {"m": {"input": 5, "output": 1, "calls": 1}}})).input_tokens == 5
