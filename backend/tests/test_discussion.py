import json

import pytest
from fastapi.testclient import TestClient

import main
import track_service
from tests.conftest import is_verifier
from tests.test_project_work import H
from tests.test_unit_content import Script, approved_track


class Talk:
    def __init__(self, on_topic=True, gate_reply=None):
        self.on_topic, self.gate_reply = on_topic, gate_reply
        self.calls = {"gate": 0, "teacher": 0}

    def rules(self):
        def gate(p):
            self.calls["gate"] += 1
            return self.gate_reply if self.gate_reply is not None else json.dumps({"on_topic": self.on_topic})

        def teacher(p):
            self.calls["teacher"] += 1
            return f"תשובת מורה {self.calls['teacher']}"

        return [(lambda s, p: is_verifier(s, p) and "שומר סף" not in s, "תקין"),
                (lambda s, p: "שומר סף של דיון" in s, gate),
                (lambda s, p: '"המורה" בכיתה' in s, teacher)]


@pytest.fixture
def client():
    track_service.TRACKS.clear()
    return TestClient(main.app)


@pytest.fixture
def unit_ready(client, fake_anthropic):
    tid = approved_track(client, fake_anthropic)
    fake_anthropic(Script().rules())
    client.post(f"/api/track/{tid}/unit/u1/content", headers=H)
    return tid


def u(tid, tail):
    return f"/api/track/{tid}/unit/u1/{tail}"


def test_cannot_open_before_the_unit_is_written(client, fake_anthropic):
    tid = approved_track(client, fake_anthropic)
    assert client.post(u(tid, "discussion/open"), headers=H).status_code == 409


def test_open_posts_the_teachers_opener_once(client, fake_anthropic, unit_ready):
    talk = Talk()
    fake_anthropic(talk.rules())
    view = client.post(u(unit_ready, "discussion/open"), headers=H).json()
    msgs = view["discussion"]["messages"]
    assert len(msgs) == 1 and msgs[0]["role"] == "teacher"
    client.post(u(unit_ready, "discussion/open"), headers=H)
    assert talk.calls["teacher"] == 1  # idempotent


def test_on_topic_message_gets_teacher_and_peer(client, fake_anthropic, unit_ready):
    fake_anthropic(Talk().rules())
    client.post(u(unit_ready, "discussion/open"), headers=H)
    r = client.post(u(unit_ready, "discussion/message"), headers=H, json={"text": "למה זה חשוב?"}).json()
    assert r["accepted"] is True
    assert [m["role"] for m in r["added"]] == ["student", "teacher", "peer"]
    assert r["unit"]["discussion"]["student_messages"] == 1 and len(r["unit"]["discussion"]["messages"]) == 4


def test_off_topic_message_gets_a_fixed_reply_and_is_not_stored(client, fake_anthropic, unit_ready):
    talk = Talk(on_topic=False)
    fake_anthropic(talk.rules())
    client.post(u(unit_ready, "discussion/open"), headers=H)
    before = talk.calls["teacher"]
    r = client.post(u(unit_ready, "discussion/message"), headers=H, json={"text": "מה המתכון לעוגה?"}).json()
    assert r["accepted"] is False and "מבוא" in r["notice"]
    assert talk.calls["teacher"] == before  # no model answer was produced
    assert len(r["unit"]["discussion"]["messages"]) == 1


def test_unreadable_gate_answer_is_an_error_and_stores_nothing(client, fake_anthropic, unit_ready):
    fake_anthropic(Talk(gate_reply="אולי").rules())
    client.post(u(unit_ready, "discussion/open"), headers=H)
    r = client.post(u(unit_ready, "discussion/message"), headers=H, json={"text": "שאלה"})
    assert r.status_code == 502
    assert len(client.get(u(unit_ready, "")[:-1]).json()["discussion"]["messages"]) == 1


def test_message_limits(client, fake_anthropic, unit_ready):
    talk = Talk()
    fake_anthropic(talk.rules())
    assert client.post(u(unit_ready, "discussion/message"), headers=H, json={"text": "x"}).status_code == 422  # not open
    client.post(u(unit_ready, "discussion/open"), headers=H)
    assert client.post(u(unit_ready, "discussion/message"), headers=H, json={"text": "  "}).status_code == 422
    assert client.post(u(unit_ready, "discussion/message"), headers=H, json={"text": "א" * 1001}).status_code == 422
    track_service.TRACKS[unit_ready].content["u1"]["discussion"]["student_messages"] = 25
    gate_before = talk.calls["gate"]
    r = client.post(u(unit_ready, "discussion/message"), headers=H, json={"text": "עוד"}).json()
    assert r["accepted"] is False and "מרבי" in r["notice"] and talk.calls["gate"] == gate_before
