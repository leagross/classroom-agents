"""The database connection: the engine, and creating the tables.

Render's free web service disk is ephemeral (wiped on every deploy/restart),
so true persistence needs an actual database, not a local SQLite file. This
module is a thin wrapper around Render's free Postgres add-on, wired in via
the DATABASE_URL environment variable.

If DATABASE_URL isn't set (e.g. running locally without a Postgres instance),
everything here becomes a no-op and the app falls back to pure in-memory
sessions, exactly as before.
"""

import logging
import os

from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError

from db import schema

log = logging.getLogger("db")

DATABASE_URL = os.environ.get("DATABASE_URL", "")
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql+psycopg2://", 1)
elif DATABASE_URL.startswith("postgresql://"):
    # Pin the driver explicitly: SQLAlchemy may otherwise prefer psycopg (v3),
    # which isn't installed — only psycopg2-binary is in requirements.txt.
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg2://", 1)

# hide_parameters: SQL errors would otherwise quote what students wrote.
_engine = create_engine(DATABASE_URL, pool_pre_ping=True, hide_parameters=True) if DATABASE_URL else None


def is_enabled() -> bool:
    return _engine is not None


def init_db():
    """Create the tables. If the database can't be reached the app still
    starts, without persistence, instead of failing to boot: everything in
    this module already no-ops when there is no engine. The failure is logged
    loudly, because that mode loses history on every restart."""
    global _engine
    if not _engine:
        return
    try:
        with _engine.begin() as conn:
            for stmt in schema.STATEMENTS:
                conn.execute(text(stmt))
    except OperationalError as e:
        log.error("[db] DATABASE UNREACHABLE — running WITHOUT persistence until restarted: %s", e)
        _engine = None
