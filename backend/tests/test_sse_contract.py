"""The server side of the SSE contract (contracts/sse_events.json).

Every event that really goes out on the wire, through the real routes, must be
a known type with exactly the documented fields. The web tests check the other
side against the same file."""

import json
import pathlib

import pytest
from fastapi.testclient import TestClient

import agent_calls
import main
import orchestrator
import session_state
from agent_calls import MissingApiKeyError
from domain.teacher_actions import BOARD_MARKER, UNDERSTOOD_MARKER
from tests.conftest import is_verifier
from tests.test_orchestrator_pipeline import PLAN, drive_to_checkpoint

CONTRACT = json.loads((pathlib.Path(__file__).parents[2] / "contracts" / "sse_events.json").read_text(encoding="utf-8"))["events"]
PY_TYPES = {"string": str, "boolean": bool, "integer": int, "object": dict}
seen_types = set()


def parse_stream(response) -> list:
    events = []
    for block in response.text.split("\n\n"):
        block = block.strip()
        if block:
            assert block.startswith("data: "), f"not an SSE data line: {block!r}"
            events.append(json.loads(block[len("data: "):]))
    return events


def check(events: list):
    assert events, "the stream was empty"
    for e in events:
        spec = CONTRACT.get(e.get("type"))
        assert spec, f"event type not in the contract: {e}"
        seen_types.add(e["type"])
        fields = {k: v for k, v in e.items() if k != "type"}
        for name, kind in spec["required"].items():
            assert name in fields, f"{e['type']} is missing {name}: {e}"
        allowed = {**spec["required"], **spec.get("optional", {})}
        for name, value in fields.items():
            assert name in allowed, f"{e['type']} carries undocumented field {name}: {e}"
            ok = isinstance(value, PY_TYPES[allowed[name]]) and not (allowed[name] == "integer" and isinstance(value, bool))
            assert ok, f"{e['type']}.{name} should be {allowed[name]}: {value!r}"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr("routers.chat.TEACHER_REPLAY_DELAY", 0)
    return TestClient(main.app)


def planned_session():
    return session_state.create_session("נושא בדיקה", pool_keys=["dani", "deep_diver"], plan=PLAN)


def test_autonomous_beats_follow_the_contract(client, fake_anthropic):
    fake_anthropic([(is_verifier, "תקין"), (lambda s, p: True, f"הסבר של המורה.\n{BOARD_MARKER}\n• נקודה")])
    session = planned_session()
    for _ in range(4):
        events = parse_stream(client.post(f"/api/session/{session.id}/continue/stream"))
        check(events)
        assert events[-1]["type"] == "done"
        if events[-1]["awaiting_user"]:
            break


def test_a_student_turn_follows_the_contract(client, fake_anthropic):
    session = drive_to_checkpoint(planned_session(), fake_anthropic)
    fake_anthropic([(is_verifier, "תקין"), (lambda s, p: True, f"כל הכבוד.\n{UNDERSTOOD_MARKER}")])
    events = parse_stream(client.post("/api/message/stream", json={"session_id": session.id, "text": "התשובה שלי"}))
    check(events)
    assert events[-1]["type"] == "done" and events[-1]["teacher_mode"]


def test_replayed_teacher_text_is_flagged_and_pool_agents_are_live(client, fake_anthropic):
    fake_anthropic([(is_verifier, "תקין"), (lambda s, p: True, "תשובה.")])
    session = session_state.create_session("נושא", pool_keys=["dani", "deep_diver"], plan=None)
    events = parse_stream(client.post("/api/message/stream", json={"session_id": session.id, "text": "שלום"}))
    check(events)
    starts = [e for e in events if e["type"] == "start"]
    assert starts[0]["key"] == "teacher" and starts[0].get("replay") is True
    assert any(e["key"] != "teacher" and "replay" not in e for e in starts)


@pytest.mark.parametrize("exc,expect", [(MissingApiKeyError(), "מפתח"), (RuntimeError("boom"), None)])
def test_failures_arrive_as_a_single_error_event(client, monkeypatch, exc, expect):
    def explode(*a, **k):
        raise exc
    monkeypatch.setattr(orchestrator, "run_action", explode)
    session = planned_session()
    events = parse_stream(client.post("/api/message/stream", json={"session_id": session.id, "text": "שלום"}))
    check(events)
    assert events[-1]["type"] == "error"
    if expect:
        assert expect in events[-1]["detail"]


def test_every_event_in_the_contract_is_actually_produced():
    """Runs last in this file's order: a contract entry nothing emits is dead
    weight that the client would keep handling for nothing."""
    if not seen_types:
        pytest.skip("depends on the scenarios above having run in this session")
    assert seen_types == set(CONTRACT), f"never seen on the wire: {set(CONTRACT) - seen_types}; unknown: {seen_types - set(CONTRACT)}"


def test_done_carries_the_lessons_running_cost(client, fake_anthropic):
    fake_anthropic([(is_verifier, "תקין"), (lambda s, p: True, "תשובה.")])
    session = session_state.create_session("נושא", pool_keys=["dani", "deep_diver"], plan=None)
    first = parse_stream(client.post("/api/message/stream", json={"session_id": session.id, "text": "שלום"}))[-1]
    second = parse_stream(client.post("/api/message/stream", json={"session_id": session.id, "text": "ועוד"}))[-1]
    for done in (first, second):
        assert set(done["usage"]) == {"input_tokens", "output_tokens", "calls", "cost_usd", "estimate", "breakdown"}
    assert second["usage"]["calls"] > first["usage"]["calls"]  # cumulative, not per turn
    assert second["usage"]["input_tokens"] > first["usage"]["input_tokens"] > 0
