import pytest
from fastapi.testclient import TestClient

import main
import track_service
from tests.test_discussion import Talk, u, unit_ready  # noqa: F401
from tests.test_project_work import H
from tests.test_unit_content import approved_track


@pytest.fixture
def client():
    track_service.TRACKS.clear()
    return TestClient(main.app)


def test_progress_requires_quiz_pass_and_a_discussion_message(client, fake_anthropic, unit_ready):
    tid = unit_ready
    rec = track_service.TRACKS[tid]
    p = track_service.progress(rec)
    assert p["units"]["u1"] == {"opened": True, "quiz_best": None, "quiz_passed": False, "discussed": False, "done": False}
    assert p["next_unit"] == "u1" and p["done_units"] == 0
    # quiz: 4 questions; correct indexes are 0,1,2,3
    client.post(u(tid, "quiz"), json={"answers": [0, 1, 2, 3]})
    assert track_service.progress(rec)["units"]["u1"]["quiz_passed"] is True
    assert track_service.progress(rec)["units"]["u1"]["done"] is False  # still no discussion
    fake_anthropic(Talk().rules())
    client.post(u(tid, "discussion/open"), headers=H)
    client.post(u(tid, "discussion/message"), headers=H, json={"text": "שאלה"})
    p = track_service.progress(rec)
    assert p["units"]["u1"]["done"] is True and p["done_units"] == 1 and p["next_unit"] is None


def test_failing_quiz_does_not_count(client, unit_ready):
    client.post(u(unit_ready, "quiz"), json={"answers": [3, 3, 3, 0]})
    assert track_service.progress(track_service.TRACKS[unit_ready])["units"]["u1"]["quiz_passed"] is False


def test_list_returns_only_known_owned_tracks(client, fake_anthropic):
    tid = approved_track(client, fake_anthropic)
    r = client.get(f"/api/tracks?ids={tid},nope").json()["tracks"]
    assert [t["id"] for t in r] == [tid]
    assert r[0]["total_units"] == 1 and r[0]["done_units"] == 0 and r[0]["state"] == "awaiting_approval"
    assert client.get("/api/tracks").json() == {"tracks": []}


def test_progress_is_part_of_the_track_record(client, unit_ready):
    body = client.get(f"/api/track/{unit_ready}").json()
    assert body["progress"]["units"]["u1"]["opened"] is True
