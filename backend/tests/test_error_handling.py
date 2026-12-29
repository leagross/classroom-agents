"""A failure becomes a message the screen can show, never a bare 500."""

import anthropic
import httpx2 as httpx  # the HTTP library anthropic and the test client use
import pytest
from fastapi.testclient import TestClient

import catalog
import main


@pytest.fixture
def client():
    # raise_server_exceptions=False: see what a browser would see, not the exception in the test.
    return TestClient(main.app, raise_server_exceptions=False)


# What the SDK raises for each status: a subclass, so the tests use the same ones.
KINDS = {400: anthropic.BadRequestError, 401: anthropic.AuthenticationError, 429: anthropic.RateLimitError}


def provider_error(status, message="boom"):
    request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    response = httpx.Response(status, request=request, json={"error": {"type": "x", "message": message}})
    return KINDS.get(status, anthropic.APIStatusError)(message, response=response, body={"error": {"message": message}})


def refuse_with(monkeypatch, exc):
    def fail():
        raise exc
    monkeypatch.setattr(catalog, "entries", fail)  # any route that reaches the model would do


def test_a_rate_limit_says_so_and_keeps_the_429(client, monkeypatch):
    refuse_with(monkeypatch, provider_error(429))
    r = client.get("/api/catalog")
    assert r.status_code == 429 and "קצב" in r.json()["detail"]


def test_an_account_problem_names_what_anthropic_said(client, monkeypatch):
    refuse_with(monkeypatch, provider_error(400, "Your credit balance is too low to access the API"))
    r = client.get("/api/catalog")
    assert r.status_code == 502
    assert "400" in r.json()["detail"] and "credit balance is too low" in r.json()["detail"]


def test_an_overloaded_service_is_not_blamed_on_the_student(client, monkeypatch):
    refuse_with(monkeypatch, provider_error(529, "Overloaded"))
    r = client.get("/api/catalog")
    assert r.status_code == 502 and "עמוס" in r.json()["detail"]


def test_a_provider_message_is_cut_and_a_bad_key_keeps_its_own_answer(client, monkeypatch):
    refuse_with(monkeypatch, provider_error(400, "x" * 5000))
    assert len(client.get("/api/catalog").json()["detail"]) < 400
    refuse_with(monkeypatch, provider_error(401, "invalid x-api-key"))
    r = client.get("/api/catalog")
    assert r.status_code == 401 and "מפתח" in r.json()["detail"]


def test_no_connection_to_anthropic(client, monkeypatch):
    refuse_with(monkeypatch, anthropic.APIConnectionError(request=httpx.Request("POST", "https://api.anthropic.com")))
    r = client.get("/api/catalog")
    assert r.status_code == 502 and "להתחבר" in r.json()["detail"]


def test_any_other_failure_is_json_too(client, monkeypatch):
    refuse_with(monkeypatch, RuntimeError("a bug"))
    r = client.get("/api/catalog")
    assert r.status_code == 500 and "משהו השתבש" in r.json()["detail"]
    assert "a bug" not in r.text  # what went wrong stays in the logs
