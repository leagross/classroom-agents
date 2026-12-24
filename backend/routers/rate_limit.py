"""Per-client request limits on the routes that call the model.

The model calls are paid for with the caller's own key, so this is not about
our bill: it stops a stuck client loop or a script from hammering the model
(and burning the user's money) and keeps one client from tying up the
server's worker threads.

A sliding window per (client, bucket), kept in this process's memory. That is
right for the single instance we run; with several instances each would count
on its own, and the limit would need a shared store such as Redis.
"""

import os
import time
from collections import defaultdict, deque

from fastapi import Depends, HTTPException, Request

WINDOW_SECONDS = 60
_hits: dict = defaultdict(deque)
_clock = time.monotonic  # replaced in tests
_last_sweep = 0.0


def client_id(request: Request) -> str:
    """Signed-in user if there is one, otherwise the address (uvicorn runs with
    --proxy-headers, so behind Render this is the real client, not the proxy)."""
    user = request.session.get("user") if "session" in request.scope else None
    if user:
        return "u:" + user["email"]
    return "ip:" + (request.client.host if request.client else "unknown")


def _sweep(now: float) -> None:
    """Forget clients that have been quiet for a window, so memory stays bounded."""
    global _last_sweep
    if now - _last_sweep < WINDOW_SECONDS:
        return
    _last_sweep = now
    for key in [k for k, q in _hits.items() if not q or now - q[-1] > WINDOW_SECONDS]:
        del _hits[key]


def limit(bucket: str, per_minute: int):
    # Browser tests build many courses in a minute; they raise the ceiling, production never sets this.
    per_minute *= int(os.environ.get("RATE_LIMIT_SCALE", "1"))
    def check(request: Request) -> None:
        now = _clock()
        _sweep(now)
        q = _hits[(client_id(request), bucket)]
        while q and now - q[0] > WINDOW_SECONDS:
            q.popleft()
        if len(q) >= per_minute:
            wait = max(1, int(WINDOW_SECONDS - (now - q[0])) + 1)
            raise HTTPException(
                status_code=429,
                detail=f"יותר מדי בקשות בזמן קצר. נסה שוב בעוד {wait} שניות.",
                headers={"Retry-After": str(wait)},
            )
        q.append(now)

    return Depends(check)


# Ordinary model calls: a chat turn, a quiz, a discussion message.
MODEL_CALL = limit("model", 30)
# Generation that runs for minutes and costs many calls: a track, a unit's
# content, a project, an edit, a lesson plan.
HEAVY_CALL = limit("heavy", 6)


def reset() -> None:
    global _last_sweep
    _hits.clear()
    _last_sweep = 0.0
