"""Settings that depend on where the server runs."""

import os
import secrets


def is_production() -> bool:
    """Render sets RENDER itself; APP_ENV=production covers any other host."""
    return bool(os.environ.get("RENDER")) or os.environ.get("APP_ENV") == "production"


def session_secret() -> str:
    """Login sessions are signed with this. A random fallback is fine locally,
    but in production it would be new on every restart and deploy and log
    everyone out, so there a missing value stops the server instead."""
    secret = os.environ.get("SESSION_SECRET")
    if secret:
        return secret
    if is_production():
        raise RuntimeError("SESSION_SECRET is not set. Set it in the environment (Render: Environment tab) before starting.")
    return secrets.token_hex(32)


def cors_origins() -> list[str]:
    """Which other websites' scripts may call the API from a browser.

    The web app is served by this same server, so its own calls are
    same-origin and need no CORS at all. In production the default is
    therefore nobody; CORS_ORIGINS (comma-separated) opens specific sites, e.g.
    a separately hosted front end. Locally everything is allowed, so the Vite
    dev server on another port works."""
    configured = [o.strip().rstrip("/") for o in os.environ.get("CORS_ORIGINS", "").split(",") if o.strip()]
    if configured:
        return configured
    return [] if is_production() else ["*"]


def admin_emails() -> set[str]:
    """Who may remove reported catalog courses: ADMIN_EMAILS, comma-separated.
    They have to sign in with Google; nobody is an admin when it is unset."""
    return {e.strip().lower() for e in os.environ.get("ADMIN_EMAILS", "").split(",") if e.strip()}
