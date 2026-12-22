import pytest

import main


def test_explicit_secret_is_used(monkeypatch):
    monkeypatch.setenv("SESSION_SECRET", "abc")
    monkeypatch.setenv("RENDER", "true")
    assert main._session_secret() == "abc"


@pytest.mark.parametrize("var,value", [("RENDER", "true"), ("APP_ENV", "production")])
def test_missing_secret_stops_production(monkeypatch, var, value):
    monkeypatch.delenv("SESSION_SECRET", raising=False)
    monkeypatch.delenv("RENDER", raising=False)
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.setenv(var, value)
    with pytest.raises(RuntimeError, match="SESSION_SECRET"):
        main._session_secret()


def test_missing_secret_is_fine_locally(monkeypatch):
    for v in ("SESSION_SECRET", "RENDER", "APP_ENV"):
        monkeypatch.delenv(v, raising=False)
    assert len(main._session_secret()) == 64
