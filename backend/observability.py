"""Structured logs, a request id on every line, and optional Sentry.

Two rules shape this file:

- A student's Anthropic key, what they wrote and what the model answered must
  not leave the server. Logs may keep a short excerpt of an unusable model
  reply (`extra={"raw": ...}`) for debugging; Sentry never gets it.
- Sentry is off unless SENTRY_DSN is set, and the app runs the same without it.
"""

import contextvars
import json
import logging
import os
import re
import sys
import time
import uuid
from datetime import datetime, timezone

import config

_request_id: contextvars.ContextVar = contextvars.ContextVar("request_id", default=None)

# Attributes every LogRecord has; anything else came from `extra=`.
_STANDARD = set(vars(logging.makeLogRecord({}))) | {"message", "asctime", "taskName", "color_message"}

# Anything shaped like a secret, wherever it turns up (an exception message, a URL).
_SECRET = re.compile(r"(sk-ant-|sk-|sk_live_|sk_test_|whsec_|xox[abprs]-|AIza)[A-Za-z0-9_\-]{6,}")


def scrub(value):
    """A copy of `value` with secret-looking strings replaced, at any depth."""
    if isinstance(value, str):
        return _SECRET.sub("[secret]", value)
    if isinstance(value, dict):
        return {k: scrub(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [scrub(v) for v in value]
    return value


def _extras(record: logging.LogRecord) -> dict:
    return {k: v for k, v in vars(record).items() if k not in _STANDARD}


class JsonFormatter(logging.Formatter):
    """One JSON object per line, so the host's log search can filter by field."""

    def format(self, record):
        entry = {
            "time": datetime.fromtimestamp(record.created, timezone.utc).isoformat(timespec="milliseconds"),
            "level": record.levelname.lower(),
            "logger": record.name,
            "message": record.getMessage(),
        }
        if _request_id.get():
            entry["request_id"] = _request_id.get()
        entry.update(_extras(record))
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(scrub(entry), ensure_ascii=False, default=str)


class TextFormatter(logging.Formatter):
    """For a developer's terminal."""

    def format(self, record):
        line = f"{record.levelname:<7} [{record.name}] {record.getMessage()}"
        extras = _extras(record)
        if _request_id.get():
            extras = {"request_id": _request_id.get(), **extras}
        if extras:
            line += " " + " ".join(f"{k}={v!r}" for k, v in extras.items())
        if record.exc_info:
            line += "\n" + self.formatException(record.exc_info)
        return scrub(line)


def setup_logging() -> None:
    """JSON in production (or LOG_FORMAT=json), plain text otherwise. Safe to call twice."""
    as_json = os.environ.get("LOG_FORMAT", "json" if config.is_production() else "text") == "json"
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter() if as_json else TextFormatter())
    handler._classroom = True

    root = logging.getLogger()
    root.handlers = [h for h in root.handlers if not getattr(h, "_classroom", False)] + [handler]
    root.setLevel(os.environ.get("LOG_LEVEL", "INFO").upper())
    logging.getLogger("httpx").setLevel(logging.WARNING)  # one line per model call is noise
    # Our own request line replaces uvicorn's, which prints full URLs,
    # including the query string of the OAuth callback.
    logging.getLogger("uvicorn.access").disabled = True


class RequestLogMiddleware:
    """Plain ASGI (not BaseHTTPMiddleware), so streamed replies pass through untouched."""

    def __init__(self, app):
        self.app = app
        self.log = logging.getLogger("request")

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        request_id = uuid.uuid4().hex[:12]  # ours, never the caller's
        token = _request_id.set(request_id)
        start = time.monotonic()
        status = 500

        async def send_with_id(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                message.setdefault("headers", []).append((b"x-request-id", request_id.encode()))
            await send(message)

        try:
            await self.app(scope, receive, send_with_id)
        finally:
            if not scope["path"].startswith("/assets"):
                # The route's template ("/api/track/{track_id}"), not the ids in the URL.
                path = getattr(scope.get("route"), "path", None) or scope["path"]
                self.log.log(
                    logging.WARNING if status >= 500 else logging.INFO,
                    "%s %s %s", scope["method"], path, status,
                    extra={"method": scope["method"], "path": path, "status": status,
                           "ms": round((time.monotonic() - start) * 1000)},
                )
            _request_id.reset(token)


# ---- Sentry ------------------------------------------------------------------

def _before_send(event, hint):
    request = event.get("request")
    if request:
        for part in ("headers", "cookies", "data", "query_string", "env"):
            request.pop(part, None)
    event.pop("user", None)
    (event.get("extra") or {}).pop("raw", None)
    if _request_id.get():
        event.setdefault("tags", {})["request_id"] = _request_id.get()
    return scrub(event)


def _before_breadcrumb(crumb, hint):
    (crumb.get("data") or {}).pop("raw", None)
    return scrub(crumb)


def init_sentry(dsn: str | None = None, **overrides) -> bool:
    """Start error reporting when a DSN is configured. Returns whether it did."""
    dsn = dsn or os.environ.get("SENTRY_DSN", "").strip()
    if not dsn:
        return False
    import sentry_sdk
    from sentry_sdk.integrations.fastapi import FastApiIntegration
    from sentry_sdk.integrations.starlette import StarletteIntegration

    off = {"mode": "off"}
    options = dict(
        dsn=dsn,
        environment="production" if config.is_production() else "development",
        release=os.environ.get("RENDER_GIT_COMMIT") or None,
        # Only the web framework. Auto-enabled integrations would include the
        # Anthropic one, which records prompts and replies.
        auto_enabling_integrations=False,
        integrations=[StarletteIntegration(), FastApiIntegration()],
        max_request_body_size="never",
        data_collection={
            "user_info": False,
            "cookies": off,
            "http_headers": {"request": off},
            "http_bodies": [],
            "url_query_params": off,
            "gen_ai": {"inputs": False, "outputs": False},
            "database_query_data": False,
            "queues": False,
            # Local variables hold api_key and the student's text.
            "stack_frame_variables": False,
        },
        before_send=_before_send,
        before_breadcrumb=_before_breadcrumb,
    )
    options.update(overrides)
    sentry_sdk.init(**options)
    return True
