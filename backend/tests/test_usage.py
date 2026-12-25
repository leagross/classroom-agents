"""Cost tracking: tokens are counted where the model is called, summed per lesson and per track."""

import usage
from usage import Usage

import pytest
from fastapi.testclient import TestClient

import main
import track_service


@pytest.fixture
def client():
    track_service.TRACKS.clear()
    return TestClient(main.app)


class _Resp:
    def __init__(self, i, o, **extra):
        self.input_tokens, self.output_tokens = i, o
        self.cache_creation_input_tokens = extra.get("cc", 0)
        self.cache_read_input_tokens = extra.get("cr", 0)


def test_usage_adds_up_per_model():
    u = Usage()
    u.record("claude-sonnet-5-5", 1000, 200)
    u.record("claude-sonnet-5-5", 500, 100)
    u.record("claude-haiku-5-5", 400, 50)
    assert (u.input_tokens, u.output_tokens, u.calls) == (1900, 350, 3)
    assert u.by_model["claude-sonnet-5-5"]["calls"] == 2


def test_cost_is_tokens_times_price_and_unknown_models_have_no_cost():
    u = Usage()
    u.record("claude-sonnet-5-5", 1_000_000, 1_000_000)
    assert u.cost_usd() == 12.0  # 2 + 10
    u.record("some-other-model", 10, 10)
    assert u.cost_usd() is None  # a partial sum would pass for a total


def test_prices_can_be_overridden(monkeypatch):
    monkeypatch.setenv("CLASSROOM_PRICES", '{"sonnet": [1, 2]}')
    u = Usage()
    u.record("claude-sonnet-5-5", 1_000_000, 1_000_000)
    assert u.cost_usd() == 3.0
    monkeypatch.setenv("CLASSROOM_PRICES", "not json")
    assert u.cost_usd() == 12.0  # falls back, does not crash a lesson


def test_round_trip_survives_garbage():
    u = Usage()
    u.record("m", 5, 6)
    assert Usage.from_dict(u.to_dict()).by_model == u.by_model
    assert Usage.from_dict(None).calls == 0
    assert Usage.from_dict({"by_model": {"m": "oops"}}).calls == 0


def test_cached_input_tokens_count_as_input():
    with usage.measure() as meter:
        usage.record_response("m", _Resp(10, 5, cc=100, cr=1000))
    assert meter.input_tokens == 1110


def test_nothing_is_recorded_outside_a_meter():
    usage.record_response("m", _Resp(10, 5))  # must not raise


def test_a_track_records_its_own_cost_and_keeps_it_across_storage(client, fake_anthropic):
    import json

    from tests.test_track_service import draft, track_json

    tid = draft(client, fake_anthropic, json.dumps(track_json())).json()["id"]
    shown = client.get(f"/api/track/{tid}").json()["usage"]
    assert shown["calls"] > 0 and shown["input_tokens"] > 0 and shown["estimate"] is True
    assert "usage_raw" not in client.get(f"/api/track/{tid}").json()  # internal detail

    restored = track_service.TrackRecord.from_dict(track_service.TRACKS[tid].to_storage(), None)
    assert restored.usage.by_model == track_service.TRACKS[tid].usage.by_model


def test_later_work_on_a_track_adds_to_the_same_total(client, fake_anthropic):
    from tests.test_track_service import draft, track_json
    import json

    tid = draft(client, fake_anthropic, json.dumps(track_json())).json()["id"]
    before = client.get(f"/api/track/{tid}").json()["usage"]["calls"]
    client.post(f"/api/track/{tid}/approve")
    assert client.get(f"/api/track/{tid}").json()["usage"]["calls"] == before  # no model call, no cost


def test_every_call_gets_room_for_thinking_on_top_of_its_answer_size():
    assert usage.with_thinking_room({"max_tokens": 100})["max_tokens"] == 100 + usage.THINKING_ROOM
    # never above what a non-streaming call may ask, and never below what the caller asked
    assert usage.with_thinking_room({"max_tokens": 16000})["max_tokens"] == usage.NON_STREAMING_LIMIT
    assert usage.with_thinking_room({"max_tokens": 30000})["max_tokens"] == 30000


def test_the_limit_is_raised_on_the_real_call_and_an_unfinished_reply_is_logged(caplog):
    seen = {}

    class Reply:
        stop_reason = "max_tokens"
        content = [type("B", (), {"type": "thinking"})()]
        usage = None

    class Messages:
        def create(self, **kwargs):
            seen.update(kwargs)
            return Reply()

    client = usage.metered(type("C", (), {"messages": Messages()})())
    client.messages.create(model="claude-sonnet-5-5", max_tokens=1000)
    assert seen["max_tokens"] == 9000
    assert "stop_reason=max_tokens" in caplog.text and "thinking" in caplog.text


def test_calls_are_split_by_job_and_cache_reads_cost_less():
    from agents import TEACHER, VERIFIER_SYSTEM_PROMPT

    with usage.measure() as meter:
        usage.record_response("claude-sonnet-5-5", _Resp(0, 0, cr=1_000_000),
                              [{"type": "text", "text": TEACHER.system_prompt}, {"type": "text", "text": "x"}])
        usage.record_response("claude-haiku-5-5", _Resp(10, 5), VERIFIER_SYSTEM_PROMPT)
    lines = meter.summary()["breakdown"]
    assert [x["kind"] for x in lines] == ["המורה", "בדיקת עובדות"]
    assert lines[0]["cost_usd"] == 0.1 and lines[0]["cache_read_tokens"] == 1_000_000  # 5% of $2
    again = Usage.from_dict(meter.to_dict())
    assert again.breakdown() == meter.breakdown()


def test_usage_stored_before_the_split_still_loads():
    old = {"by_model": {"claude-sonnet-5-5": {"input": 1_000_000, "output": 0, "calls": 1}}}
    loaded = Usage.from_dict(old)
    assert loaded.cost_usd() == 2.0 and loaded.breakdown() == []
