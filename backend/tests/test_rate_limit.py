import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.middleware.sessions import SessionMiddleware

from routers import rate_limit


@pytest.fixture
def clock(monkeypatch):
    t = {"now": 1000.0}
    monkeypatch.setattr(rate_limit, "_clock", lambda: t["now"])
    return t


def make_app(per_minute=3):
    app = FastAPI()
    app.add_middleware(SessionMiddleware, secret_key="x")

    @app.get("/a", dependencies=[rate_limit.limit("a", per_minute)])
    def a():
        return "ok"

    @app.get("/b", dependencies=[rate_limit.limit("b", per_minute)])
    def b():
        return "ok"

    return app


def test_blocks_after_the_limit_with_retry_after(clock):
    c = TestClient(make_app())
    assert [c.get("/a").status_code for _ in range(3)] == [200, 200, 200]
    r = c.get("/a")
    assert r.status_code == 429 and int(r.headers["Retry-After"]) >= 1 and "שניות" in r.json()["detail"]


def test_window_slides(clock):
    c = TestClient(make_app())
    for _ in range(3):
        c.get("/a")
    assert c.get("/a").status_code == 429
    clock["now"] += 61
    assert c.get("/a").status_code == 200


def test_buckets_are_independent(clock):
    c = TestClient(make_app())
    for _ in range(3):
        c.get("/a")
    assert c.get("/b").status_code == 200


def test_clients_are_independent(clock):
    app = make_app()
    one, two = TestClient(app, client=("1.1.1.1", 1)), TestClient(app, client=("2.2.2.2", 1))
    for _ in range(3):
        one.get("/a")
    assert one.get("/a").status_code == 429 and two.get("/a").status_code == 200


def test_rejected_requests_do_not_extend_the_block(clock):
    c = TestClient(make_app())
    for _ in range(3):
        c.get("/a")
    for _ in range(20):
        clock["now"] += 1
        c.get("/a")  # keeps hammering while blocked
    clock["now"] += 45  # 65s since the first accepted hit
    assert c.get("/a").status_code == 200


def test_quiet_clients_are_forgotten(clock):
    c = TestClient(make_app())
    c.get("/a")
    assert len(rate_limit._hits) == 1
    clock["now"] += 200
    TestClient(make_app(), client=("9.9.9.9", 1)).get("/a")
    assert len(rate_limit._hits) == 1  # the first client was swept


def test_real_routes_are_limited(clock):
    import main
    c = TestClient(main.app)
    codes = [c.post("/api/track/analyze", json={"goal": "x"}).status_code for _ in range(31)]
    assert codes[-1] == 429 and 429 not in codes[:30]
