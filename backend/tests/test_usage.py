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
    assert u.cost_usd() == 18.0  # 3 + 15
    u.record("some-other-model", 10, 10)
    assert u.cost_usd() is None  # a partial sum would pass for a total


def test_prices_can_be_overridden(monkeypatch):
    monkeypatch.setenv("CLASSROOM_PRICES", '{"sonnet": [1, 2]}')
    u = Usage()
    u.record("claude-sonnet-5-5", 1_000_000, 1_000_000)
    assert u.cost_usd() == 3.0
    monkeypatch.setenv("CLASSROOM_PRICES", "not json")
    assert u.cost_usd() == 18.0  # falls back, does not crash a lesson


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
