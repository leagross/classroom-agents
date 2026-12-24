import pytest
from fastapi.testclient import TestClient

import cost_estimate
import main


def test_a_longer_track_costs_more_and_high_is_never_below_low():
    small, big = cost_estimate.estimate(300), cost_estimate.estimate(4800)
    for part in ("build", "study"):
        for e in (small, big):
            assert e[part]["high"]["cost_usd"] >= e[part]["low"]["cost_usd"] > 0
        assert big[part]["high"]["input_tokens"] > small[part]["high"]["input_tokens"]
    assert small["units"]["high"] >= small["units"]["low"] >= 1


def test_uploads_make_the_build_dearer():
    assert cost_estimate.estimate(600, uploads=5)["build"]["low"]["input_tokens"] > cost_estimate.estimate(600)["build"]["low"]["input_tokens"]


def test_the_builders_output_cap_bounds_the_estimate():
    huge = cost_estimate.estimate(20_000)["build"]["high"]
    per_round_cap = cost_estimate.BUILDER_MAX_TOKENS + cost_estimate.REVIEW[1]
    assert huge["output_tokens"] <= cost_estimate.ANALYSIS[1] + cost_estimate.MAX_ROUNDS * per_round_cap


def test_it_says_it_is_an_estimate_and_what_it_leaves_out():
    e = cost_estimate.estimate(600)
    assert e["estimate"] is True and e["left_out"]


def test_endpoint_needs_no_key_and_rejects_nonsense():
    c = TestClient(main.app)
    ok = c.get("/api/track/estimate", params={"minutes": 600})
    assert ok.status_code == 200 and ok.json()["build"]["low"]["calls"] >= 3
    assert c.get("/api/track/estimate", params={"minutes": 5}).status_code == 422
    assert c.get("/api/track/estimate").status_code == 422
