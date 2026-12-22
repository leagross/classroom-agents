from fastapi import FastAPI
from fastapi.testclient import TestClient

from routers.deps import ApiKey, anthropic_key


def test_blank_or_missing_header_is_no_key():
    assert anthropic_key(None) is None
    assert anthropic_key("   ") is None
    assert anthropic_key(" sk-ant-x ") == "sk-ant-x"


def test_dependency_hands_the_trimmed_header_to_a_route():
    app = FastAPI()

    @app.get("/k")
    def k(key: str | None = ApiKey):
        return {"key": key}

    c = TestClient(app)
    assert c.get("/k", headers={"X-Anthropic-Key": " sk-ant-test "}).json() == {"key": "sk-ant-test"}
    assert c.get("/k", headers={"X-Anthropic-Key": " "}).json() == {"key": None}
    assert c.get("/k").json() == {"key": None}
