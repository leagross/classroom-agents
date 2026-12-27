"""A course published once is taken by others without paying again, and nothing
personal goes with it."""

import json

import pytest
from fastapi.testclient import TestClient

import catalog
import main
from tests.test_unit_content import H, Script, approved_track, client  # noqa: F401


@pytest.fixture(autouse=True)
def empty_catalog():
    catalog.ENTRIES.clear()


def test_publish_then_take_copies_material_and_nothing_personal(client, fake_anthropic):
    tid = approved_track(client, fake_anthropic)
    fake_anthropic(Script().rules())
    unit_id = client.get(f"/api/track/{tid}").json()["track"]["courses"][0]["units"][0]["id"]
    unit = client.post(f"/api/track/{tid}/unit/{unit_id}/content", headers=H).json()
    client.post(f"/api/track/{tid}/unit/{unit_id}/quiz", json={"answers": [0] * len(unit["quiz"])})

    entry_id = client.get(f"/api/track/{tid}").json()["catalog_id"]  # approving shared it
    assert entry_id and entry_id != tid  # the track id opens the track, so it is never shown
    listed = client.get("/api/catalog").json()["courses"]
    assert listed[0]["written_units"] == 1
    shared = json.dumps(catalog.ENTRIES[entry_id], ensure_ascii=False)
    assert "ללמוד" not in shared and "attempts" not in shared  # the typed goal and the scores stay

    fake_anthropic([(lambda s, p: True, lambda p: pytest.fail("taking a course must not call the model"))])
    other = TestClient(main.app)
    new_id = other.post(f"/api/catalog/{entry_id}/take").json()["track_id"]
    copy = other.get(f"/api/track/{new_id}").json()
    assert new_id != tid and copy["approved"] and copy["usage"]["calls"] == 0
    assert copy["progress"]["units"][unit_id] == {
        "opened": False, "quiz_best": None, "quiz_passed": False, "discussed": False, "done": False}
    mine = other.get(f"/api/track/{new_id}/unit/{unit_id}").json()
    assert mine["generated"] and mine["quiz"] == unit["quiz"] and mine["attempts"] == []
    assert other.post(f"/api/track/{new_id}/publish").status_code == 409  # no duplicates in the catalog

    assert client.post(f"/api/track/{tid}/unpublish").json()["catalog_id"] is None
    assert client.get("/api/catalog").json()["courses"] == []
    assert other.post(f"/api/catalog/{entry_id}/take").status_code == 404
    assert other.get(f"/api/track/{new_id}").status_code == 200  # the copy stays


def test_a_removed_course_stays_removed_until_shared_again(client, fake_anthropic):
    tid = approved_track(client, fake_anthropic)
    client.post(f"/api/track/{tid}/unpublish")
    fake_anthropic(Script().rules())
    unit_id = client.get(f"/api/track/{tid}").json()["track"]["courses"][0]["units"][0]["id"]
    client.post(f"/api/track/{tid}/unit/{unit_id}/content", headers=H)
    client.post(f"/api/track/{tid}/approve")
    assert client.get("/api/catalog").json()["courses"] == []
    assert client.post(f"/api/track/{tid}/publish").json()["unshared"] is False


def test_publishing_again_updates_the_same_entry(client, fake_anthropic):
    tid = approved_track(client, fake_anthropic)
    first = client.post(f"/api/track/{tid}/publish").json()["catalog_id"]
    assert client.post(f"/api/track/{tid}/publish").json()["catalog_id"] == first
    assert len(client.get("/api/catalog").json()["courses"]) == 1


def test_a_course_with_uploaded_material_cannot_be_shared(client, fake_anthropic):
    tid = approved_track(client, fake_anthropic)
    import track_service
    client.post(f"/api/track/{tid}/unpublish")
    track_service.TRACKS[tid].uploads = [{"id": "u", "title": "הסיכום שלי", "text": "פרטי"}]
    r = client.post(f"/api/track/{tid}/publish")
    assert r.status_code == 409 and client.get("/api/catalog").json()["courses"] == []


def test_an_approved_course_with_uploads_is_not_shared_by_itself(client, fake_anthropic):
    tid = approved_track(client, fake_anthropic, uploads=[{"title": "שלי", "text": "חומר פרטי שלי"}])
    assert client.get(f"/api/track/{tid}").json()["catalog_id"] is None
    assert client.get("/api/catalog").json()["courses"] == []


def _report(entry_id, who, reason="wrong"):
    catalog.report(entry_id, reason, "הערה", who)


def test_enough_different_reporters_hide_a_course(client, fake_anthropic):
    tid = approved_track(client, fake_anthropic)
    entry_id = client.get(f"/api/track/{tid}").json()["catalog_id"]
    for _ in range(5):  # the same person counts once
        assert client.post(f"/api/catalog/{entry_id}/report", json={"reason": "wrong"}).status_code in (200, 429)
    _report(entry_id, "b")
    assert len(client.get("/api/catalog").json()["courses"]) == 1
    _report(entry_id, "c")
    assert client.get("/api/catalog").json()["courses"] == []
    assert client.post(f"/api/catalog/{entry_id}/take").status_code == 404
    assert client.get(f"/api/track/{tid}").json()["catalog_status"] == "hidden"
    # Taking it out and sharing again does not wash the reports away.
    client.post(f"/api/track/{tid}/unpublish")
    assert client.post(f"/api/track/{tid}/publish").json()["catalog_status"] == "hidden"


def test_only_an_admin_removes_and_a_removed_course_stays_out(client, fake_anthropic, monkeypatch):
    tid = approved_track(client, fake_anthropic)
    fake_anthropic(Script().rules())
    unit_id = client.get(f"/api/track/{tid}").json()["track"]["courses"][0]["units"][0]["id"]
    client.post(f"/api/track/{tid}/unit/{unit_id}/content", headers=H)
    entry_id = client.get(f"/api/track/{tid}").json()["catalog_id"]
    _report(entry_id, "a", "personal")
    for path in ("remove", "dismiss"):
        assert client.post(f"/api/admin/catalog/{entry_id}/{path}").status_code == 403
    assert client.get("/api/admin/catalog").status_code == 403

    monkeypatch.setenv("ADMIN_EMAILS", "Boss@example.com")
    monkeypatch.setattr("routers.catalog._user_email", lambda request: "boss@example.com")
    listed = client.get("/api/admin/catalog").json()["courses"]
    assert listed[0]["reports"] == [{"reason": "מכיל פרטים אישיים", "note": "הערה"}]
    assert client.post(f"/api/admin/catalog/{entry_id}/remove").status_code == 200
    assert client.get("/api/catalog").json()["courses"] == []
    # Kept, not erased: a compromised or mistaken removal is still undoable.
    assert catalog.ENTRIES[entry_id]["content"]
    client.post(f"/api/track/{tid}/unpublish")
    r = client.post(f"/api/track/{tid}/publish")
    assert r.status_code == 409 and "הוסר" in r.json()["detail"]


def test_a_removal_is_logged_and_can_be_undone(client, fake_anthropic, monkeypatch, caplog):
    tid = approved_track(client, fake_anthropic)
    entry_id = client.get(f"/api/track/{tid}").json()["catalog_id"]
    monkeypatch.setenv("ADMIN_EMAILS", "boss@example.com")
    monkeypatch.setattr("routers.catalog._user_email", lambda request: "boss@example.com")

    assert client.post(f"/api/admin/catalog/{entry_id}/restore").status_code == 404  # nothing to undo yet
    client.post(f"/api/admin/catalog/{entry_id}/remove")
    assert "boss@example.com" in caplog.text and entry_id in caplog.text

    removed = client.get("/api/admin/catalog").json()["removed"]
    assert removed[0]["id"] == entry_id
    assert client.get("/api/catalog").json()["courses"] == []
    assert client.post(f"/api/admin/catalog/{entry_id}/restore").status_code == 200
    assert len(client.get("/api/catalog").json()["courses"]) == 1
    assert client.get("/api/admin/catalog").json()["removed"] == []
    assert client.get(f"/api/track/{tid}").json()["catalog_status"] == "listed"


def test_dismissing_reports_brings_a_course_back(client, fake_anthropic):
    tid = approved_track(client, fake_anthropic)
    entry_id = client.get(f"/api/track/{tid}").json()["catalog_id"]
    for who in "abc":
        _report(entry_id, who)
    catalog.dismiss(entry_id, "boss@example.com")
    assert len(client.get("/api/catalog").json()["courses"]) == 1


def test_an_unknown_reason_is_refused(client, fake_anthropic):
    tid = approved_track(client, fake_anthropic)
    entry_id = client.get(f"/api/track/{tid}").json()["catalog_id"]
    assert client.post(f"/api/catalog/{entry_id}/report", json={"reason": "x"}).status_code == 422
