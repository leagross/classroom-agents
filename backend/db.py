"""Optional Postgres persistence for lessons and their messages.

Render's free web service disk is ephemeral (wiped on every deploy/restart),
so true persistence needs an actual database, not a local SQLite file. This
module is a thin wrapper around Render's free Postgres add-on, wired in via
the DATABASE_URL environment variable.

If DATABASE_URL isn't set (e.g. running locally without a Postgres instance),
everything here becomes a no-op and the app falls back to pure in-memory
sessions, exactly as before.
"""

import json
import os

from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError

DATABASE_URL = os.environ.get("DATABASE_URL", "")
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql+psycopg2://", 1)
elif DATABASE_URL.startswith("postgresql://"):
    # Pin the driver explicitly: SQLAlchemy may otherwise prefer psycopg (v3),
    # which isn't installed — only psycopg2-binary is in requirements.txt.
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg2://", 1)

_engine = create_engine(DATABASE_URL, pool_pre_ping=True) if DATABASE_URL else None

_SCHEMA_STATEMENTS = [
    """
    CREATE TABLE IF NOT EXISTS lessons (
        id TEXT PRIMARY KEY,
        topic TEXT NOT NULL,
        pool_keys TEXT NOT NULL,
        round_count INTEGER NOT NULL DEFAULT 0,
        pool_turn_index INTEGER NOT NULL DEFAULT 0,
        next_jester_round INTEGER NOT NULL,
        user_email TEXT,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    # Older deployments created the table before these columns existed.
    "ALTER TABLE lessons ADD COLUMN IF NOT EXISTS user_email TEXT",
    "CREATE INDEX IF NOT EXISTS idx_lessons_user_email ON lessons(user_email)",
    "ALTER TABLE lessons ADD COLUMN IF NOT EXISTS plan TEXT",
    "ALTER TABLE lessons ADD COLUMN IF NOT EXISTS activity_index INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE lessons ADD COLUMN IF NOT EXISTS autonomous_turns_used INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE lessons ADD COLUMN IF NOT EXISTS awaiting_user BOOLEAN NOT NULL DEFAULT true",
    # The teacher's explicit mode (domain/teacher_mode.py). Before this column
    # existed, the mode had to be guessed from awaiting_user/activity_index,
    # which cannot distinguish "about to teach" from "re-teaching after a
    # misunderstanding" from "mid-chatter" — so a restart mid-activity
    # re-taught material the student had already heard. NULL means a row
    # written before this column existed; SessionRepository derives a safe
    # mode for those (see _mode_from_legacy_row).
    "ALTER TABLE lessons ADD COLUMN IF NOT EXISTS teacher_mode TEXT",
    "ALTER TABLE lessons ADD COLUMN IF NOT EXISTS resume_mode TEXT",
    "ALTER TABLE lessons ADD COLUMN IF NOT EXISTS homework_delivered BOOLEAN NOT NULL DEFAULT false",
    """
    CREATE TABLE IF NOT EXISTS tracks (
        id TEXT PRIMARY KEY,
        user_email TEXT,
        data TEXT NOT NULL,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS messages (
        id SERIAL PRIMARY KEY,
        lesson_id TEXT NOT NULL REFERENCES lessons(id) ON DELETE CASCADE,
        agent_key TEXT NOT NULL,
        display_name TEXT NOT NULL,
        color TEXT NOT NULL,
        content TEXT NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_messages_lesson_id ON messages(lesson_id)",
    """
    CREATE TABLE IF NOT EXISTS users (
        email TEXT PRIMARY KEY,
        name TEXT,
        picture TEXT,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        last_login_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS subscriptions (
        user_email TEXT PRIMARY KEY,
        stripe_customer_id TEXT,
        stripe_subscription_id TEXT,
        plan TEXT NOT NULL DEFAULT 'free',
        status TEXT NOT NULL DEFAULT 'none',
        current_period_end TIMESTAMPTZ,
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS syllabi (
        id TEXT PRIMARY KEY,
        topic TEXT NOT NULL,
        lessons TEXT NOT NULL,
        user_email TEXT,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_syllabi_user_email ON syllabi(user_email)",
    # The learner profile a syllabus was built for, so each lesson's plan —
    # generated lazily, possibly days later — is written for the same student.
    "ALTER TABLE syllabi ADD COLUMN IF NOT EXISTS profile TEXT",
    "ALTER TABLE lessons ADD COLUMN IF NOT EXISTS syllabus_id TEXT",
    "ALTER TABLE lessons ADD COLUMN IF NOT EXISTS syllabus_lesson_index INTEGER",
]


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
            for stmt in _SCHEMA_STATEMENTS:
                conn.execute(text(stmt))
    except OperationalError as e:
        print(f"[db] DATABASE UNREACHABLE — running WITHOUT persistence until restarted: {e}")
        _engine = None


def insert_lesson(
    lesson_id: str,
    topic: str,
    pool_keys: str,
    next_jester_round: int,
    user_email: str | None = None,
    plan: dict | None = None,
    awaiting_user: bool = True,
    syllabus_id: str | None = None,
    syllabus_lesson_index: int | None = None,
):
    if not _engine:
        return
    with _engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO lessons "
                "(id, topic, pool_keys, next_jester_round, user_email, plan, awaiting_user, "
                "syllabus_id, syllabus_lesson_index) "
                "VALUES (:id, :topic, :pool_keys, :njr, :user_email, :plan, :awaiting_user, "
                ":syllabus_id, :syllabus_lesson_index)"
            ),
            {
                "id": lesson_id, "topic": topic, "pool_keys": pool_keys,
                "njr": next_jester_round, "user_email": user_email,
                "plan": json.dumps(plan) if plan else None,
                "awaiting_user": awaiting_user,
                "syllabus_id": syllabus_id,
                "syllabus_lesson_index": syllabus_lesson_index,
            },
        )


def update_lesson_state(lesson_id: str, round_count: int, pool_turn_index: int, next_jester_round: int):
    if not _engine:
        return
    with _engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE lessons SET round_count = :rc, pool_turn_index = :pti, "
                "next_jester_round = :njr WHERE id = :id"
            ),
            {"rc": round_count, "pti": pool_turn_index, "njr": next_jester_round, "id": lesson_id},
        )


def delete_lesson(lesson_id: str):
    """Messages cascade-delete via the FK (ON DELETE CASCADE) on messages.lesson_id."""
    if not _engine:
        return
    with _engine.begin() as conn:
        conn.execute(text("DELETE FROM lessons WHERE id = :id"), {"id": lesson_id})


def update_lesson_plan_state(
    lesson_id: str,
    activity_index: int,
    autonomous_turns_used: int,
    awaiting_user: bool,
    teacher_mode: str | None = None,
    resume_mode: str | None = None,
    homework_delivered: bool = False,
):
    """awaiting_user is still written even though teacher_mode now subsumes
    it, because it's read directly by main._lesson_status, the dashboard
    counts, list_lessons_for_user and the frontend."""
    if not _engine:
        return
    with _engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE lessons SET activity_index = :ai, autonomous_turns_used = :atu, "
                "awaiting_user = :au, teacher_mode = :tm, resume_mode = :rm, "
                "homework_delivered = :hd WHERE id = :id"
            ),
            {
                "ai": activity_index, "atu": autonomous_turns_used, "au": awaiting_user,
                "tm": teacher_mode, "rm": resume_mode, "hd": homework_delivered,
                "id": lesson_id,
            },
        )


def insert_message(lesson_id: str, agent_key: str, display_name: str, color: str, content: str):
    if not _engine:
        return
    with _engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO messages (lesson_id, agent_key, display_name, color, content) "
                "VALUES (:lesson_id, :agent_key, :display_name, :color, :content)"
            ),
            {
                "lesson_id": lesson_id,
                "agent_key": agent_key,
                "display_name": display_name,
                "color": color,
                "content": content,
            },
        )


def list_lessons_for_user(user_email: str, limit: int = 20):
    if not _engine:
        return []
    with _engine.begin() as conn:
        rows = conn.execute(
            text(
                """
                SELECT id, topic, round_count, created_at, plan, activity_index, awaiting_user
                FROM lessons
                WHERE user_email = :user_email
                ORDER BY created_at DESC
                LIMIT :limit
                """
            ),
            {"user_email": user_email, "limit": limit},
        ).mappings().all()
        lessons = [dict(r) for r in rows]
        for lesson in lessons:
            lesson["plan"] = json.loads(lesson["plan"]) if lesson.get("plan") else None
        return lessons


def load_lesson(lesson_id: str):
    if not _engine:
        return None
    with _engine.begin() as conn:
        row = conn.execute(
            text(
                "SELECT topic, pool_keys, round_count, pool_turn_index, next_jester_round, "
                "plan, activity_index, autonomous_turns_used, awaiting_user, "
                "teacher_mode, resume_mode, homework_delivered, "
                "syllabus_id, syllabus_lesson_index "
                "FROM lessons WHERE id = :id"
            ),
            {"id": lesson_id},
        ).mappings().first()
        if not row:
            return None
        lesson = dict(row)
        lesson["plan"] = json.loads(lesson["plan"]) if lesson.get("plan") else None
        return lesson


def upsert_user(email: str, name: str | None, picture: str | None):
    """Record of who has signed in — identity only. Never stores the user's
    Anthropic API key (that stays browser-only, per the app's BYOK policy)."""
    if not _engine:
        return
    with _engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO users (email, name, picture)
                VALUES (:email, :name, :picture)
                ON CONFLICT (email) DO UPDATE SET
                    name = EXCLUDED.name,
                    picture = EXCLUDED.picture,
                    last_login_at = now()
                """
            ),
            {"email": email, "name": name, "picture": picture},
        )


def get_subscription(user_email: str):
    if not _engine:
        return None
    with _engine.begin() as conn:
        row = conn.execute(
            text(
                "SELECT plan, status, current_period_end, stripe_customer_id, stripe_subscription_id "
                "FROM subscriptions WHERE user_email = :email"
            ),
            {"email": user_email},
        ).mappings().first()
        return dict(row) if row else None


def upsert_subscription(
    user_email: str,
    plan: str,
    status: str,
    stripe_customer_id: str | None = None,
    stripe_subscription_id: str | None = None,
    current_period_end=None,
):
    if not _engine:
        return
    with _engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO subscriptions
                    (user_email, plan, status, stripe_customer_id, stripe_subscription_id, current_period_end)
                VALUES
                    (:email, :plan, :status, :customer_id, :subscription_id, :period_end)
                ON CONFLICT (user_email) DO UPDATE SET
                    plan = EXCLUDED.plan,
                    status = EXCLUDED.status,
                    stripe_customer_id = COALESCE(EXCLUDED.stripe_customer_id, subscriptions.stripe_customer_id),
                    stripe_subscription_id = EXCLUDED.stripe_subscription_id,
                    current_period_end = EXCLUDED.current_period_end,
                    updated_at = now()
                """
            ),
            {
                "email": user_email,
                "plan": plan,
                "status": status,
                "customer_id": stripe_customer_id,
                "subscription_id": stripe_subscription_id,
                "period_end": current_period_end,
            },
        )


def count_lessons_this_month(user_email: str) -> int:
    if not _engine:
        return 0
    with _engine.begin() as conn:
        row = conn.execute(
            text(
                """
                SELECT COUNT(*) AS n FROM lessons
                WHERE user_email = :email
                  AND created_at >= date_trunc('month', now())
                """
            ),
            {"email": user_email},
        ).mappings().first()
        return row["n"] if row else 0


def load_messages(lesson_id: str):
    if not _engine:
        return []
    with _engine.begin() as conn:
        rows = conn.execute(
            text(
                "SELECT agent_key, display_name, color, content FROM messages "
                "WHERE lesson_id = :id ORDER BY id ASC"
            ),
            {"id": lesson_id},
        ).mappings().all()
        return [dict(r) for r in rows]


def insert_syllabus(
    syllabus_id: str, topic: str, lessons: list, user_email: str | None = None, profile: dict | None = None
):
    if not _engine:
        return
    with _engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO syllabi (id, topic, lessons, user_email, profile) "
                "VALUES (:id, :topic, :lessons, :user_email, :profile)"
            ),
            {
                "id": syllabus_id, "topic": topic,
                "lessons": json.dumps(lessons, ensure_ascii=False),
                "user_email": user_email,
                "profile": json.dumps(profile, ensure_ascii=False) if profile else None,
            },
        )


def update_syllabus_lessons(syllabus_id: str, lessons: list):
    if not _engine:
        return
    with _engine.begin() as conn:
        conn.execute(
            text("UPDATE syllabi SET lessons = :lessons WHERE id = :id"),
            {"lessons": json.dumps(lessons, ensure_ascii=False), "id": syllabus_id},
        )


def load_syllabus(syllabus_id: str):
    if not _engine:
        return None
    with _engine.begin() as conn:
        row = conn.execute(
            text("SELECT id, topic, lessons, user_email, profile FROM syllabi WHERE id = :id"),
            {"id": syllabus_id},
        ).mappings().first()
        if not row:
            return None
        syllabus = dict(row)
        syllabus["lessons"] = json.loads(syllabus["lessons"])
        syllabus["profile"] = json.loads(syllabus["profile"]) if syllabus.get("profile") else None
        return syllabus


def list_syllabi_for_user(user_email: str, limit: int = 20):
    if not _engine:
        return []
    with _engine.begin() as conn:
        rows = conn.execute(
            text(
                """
                SELECT id, topic, lessons, created_at
                FROM syllabi
                WHERE user_email = :user_email
                ORDER BY created_at DESC
                LIMIT :limit
                """
            ),
            {"user_email": user_email, "limit": limit},
        ).mappings().all()
        out = []
        for r in rows:
            d = dict(r)
            d["lessons"] = json.loads(d["lessons"])
            out.append(d)
        return out


def save_track(track_id: str, user_email: str | None, data: dict):
    if not _engine:
        return
    with _engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO tracks (id, user_email, data) VALUES (:id, :email, :data) "
                "ON CONFLICT (id) DO UPDATE SET data = :data, updated_at = now()"
            ),
            {"id": track_id, "email": user_email, "data": json.dumps(data, ensure_ascii=False)},
        )


def load_track(track_id: str):
    if not _engine:
        return None
    with _engine.begin() as conn:
        row = conn.execute(
            text("SELECT user_email, data FROM tracks WHERE id = :id"), {"id": track_id}
        ).mappings().first()
    return {"user_email": row["user_email"], "data": json.loads(row["data"])} if row else None


def list_tracks_for_user(user_email: str, limit: int = 50):
    if not _engine:
        return []
    with _engine.begin() as conn:
        rows = conn.execute(
            text("SELECT id, data FROM tracks WHERE user_email = :e ORDER BY updated_at DESC LIMIT :n"),
            {"e": user_email, "n": limit},
        ).mappings().all()
    return [{"id": r["id"], "data": json.loads(r["data"])} for r in rows]
