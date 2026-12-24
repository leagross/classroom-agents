"""Logs are structured, carry a request id, and neither they nor Sentry get the student's key or text."""

import json
import logging

import pytest
import sentry_sdk
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sentry_sdk.transport import Transport

import main
import observability

KEY = "sk-ant-api03-SECRETSECRETSECRET"
# Defined up here, away from the code that uses them: Sentry attaches the source
# lines around each frame, and a literal written there would look like a leak.
STUDENT_TEXT = "מה שהתלמיד כתב"
MODEL_REPLY = "what the model said"
QUERY_SECRET = "oauth-code"
COOKIE = "abc123cookie"


def record(msg="hello %s", args=("world",), **extra):
    r = logging.LogRecord("t", logging.WARNING, __file__, 1, msg, args, None)
    vars(r).update(extra)
    return r


def test_json_lines_carry_the_message_level_and_extras():
    entry = json.loads(observability.JsonFormatter().format(record(status=502)))
    assert entry["message"] == "hello world" and entry["level"] == "warning" and entry["status"] == 502


@pytest.mark.parametrize("formatter", [observability.JsonFormatter(), observability.TextFormatter()])
def test_a_secret_is_never_printed(formatter):
    line = formatter.format(record("bad key %s", (KEY,), raw=f"reply with {KEY}"))
    assert "SECRET" not in line and "[secret]" in line


def test_every_response_has_a_request_id_and_one_log_line_with_the_route_template(caplog):
    with caplog.at_level(logging.INFO, logger="request"):
        r = TestClient(main.app).get("/api/track/does-not-exist", headers={"X-Request-ID": "from-the-caller"})
    rid = r.headers["x-request-id"]
    assert rid and rid != "from-the-caller"
    line = [x for x in caplog.records if x.name == "request"][-1]
    assert (line.method, line.path, line.status) == ("GET", "/api/track/{track_id}", 404)
    assert line.ms >= 0


def test_sentry_stays_off_without_a_dsn(monkeypatch):
    monkeypatch.delenv("SENTRY_DSN", raising=False)
    assert observability.init_sentry() is False


class Capture(Transport):
    def __init__(self):
        super().__init__()
        self.sent = []

    def capture_envelope(self, envelope):
        self.sent += [item.payload.json for item in envelope.items if item.type == "event"]


def test_a_crash_reaches_sentry_without_the_key_the_body_or_local_variables():
    transport = Capture()
    assert observability.init_sentry("https://public@example.invalid/1", transport=transport)
    try:
        app = FastAPI()

        @app.post("/boom")
        def boom(payload: dict):
            api_key = KEY  # noqa: F841 — a local variable must not be reported
            student_text = payload["text"]  # noqa: F841
            logging.getLogger("t").warning("unusable reply", extra={"raw": MODEL_REPLY})
            raise RuntimeError(f"failed with {KEY}")

        TestClient(app, raise_server_exceptions=False).post(
            f"/boom?code={QUERY_SECRET}", json={"text": STUDENT_TEXT},
            headers={"X-Anthropic-Key": KEY, "Cookie": f"session={COOKIE}"})
        sentry_sdk.flush()
    finally:
        sentry_sdk.init()  # switch it off again for the other tests

    assert transport.sent, "nothing was reported"
    sent = json.dumps(transport.sent, ensure_ascii=False)
    assert "RuntimeError" in sent
    # "SECRETSECRET" rather than "SECRET": the variable names in the source lines are fine.
    for leak in ("SECRETSECRET", STUDENT_TEXT, MODEL_REPLY, QUERY_SECRET, COOKIE):
        assert leak not in sent, leak
