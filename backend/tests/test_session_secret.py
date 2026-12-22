import pytest

import config


def test_explicit_secret_is_used(monkeypatch):
    monkeypatch.setenv("SESSION_SECRET", "abc")
    monkeypatch.setenv("RENDER", "true")
    assert config.session_secret() == "abc"


@pytest.mark.parametrize("var,value", [("RENDER", "true"), ("APP_ENV", "production")])
def test_missing_secret_stops_production(monkeypatch, var, value):
    monkeypatch.delenv("SESSION_SECRET", raising=False)
    monkeypatch.delenv("RENDER", raising=False)
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.setenv(var, value)
    with pytest.raises(RuntimeError, match="SESSION_SECRET"):
        config.session_secret()


def test_missing_secret_is_fine_locally(monkeypatch):
    for v in ("SESSION_SECRET", "RENDER", "APP_ENV"):
        monkeypatch.delenv(v, raising=False)
    assert len(config.session_secret()) == 64


def test_cors_is_closed_in_production_and_open_locally(monkeypatch):
    for v in ("CORS_ORIGINS", "RENDER", "APP_ENV"):
        monkeypatch.delenv(v, raising=False)
    assert config.cors_origins() == ["*"]
    monkeypatch.setenv("RENDER", "true")
    assert config.cors_origins() == []
    monkeypatch.setenv("CORS_ORIGINS", "https://a.example/, https://b.example")
    assert config.cors_origins() == ["https://a.example", "https://b.example"]


def test_cors_headers_follow_the_setting():
    from fastapi import FastAPI
    from fastapi.middleware.cors import CORSMiddleware
    from fastapi.testclient import TestClient

    def call(origins):
        app = FastAPI()
        app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["*"], allow_headers=["*"])
        app.get("/x")(lambda: "ok")
        return TestClient(app).get("/x", headers={"Origin": "https://evil.example"}).headers.get("access-control-allow-origin")

    assert call([]) is None
    assert call(["https://app.example"]) is None
    assert call(["*"]) == "*"
