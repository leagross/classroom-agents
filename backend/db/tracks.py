"""Tracks: multi-course learning paths, stored whole as JSON."""

import json

from sqlalchemy import text

from db import connection


def save_track(track_id: str, user_email: str | None, data: dict):
    if not connection._engine:
        return
    with connection._engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO tracks (id, user_email, data) VALUES (:id, :email, :data) "
                "ON CONFLICT (id) DO UPDATE SET data = :data, updated_at = now()"
            ),
            {"id": track_id, "email": user_email, "data": json.dumps(data, ensure_ascii=False)},
        )


def load_track(track_id: str):
    if not connection._engine:
        return None
    with connection._engine.begin() as conn:
        row = conn.execute(
            text("SELECT user_email, data FROM tracks WHERE id = :id"), {"id": track_id}
        ).mappings().first()
    return {"user_email": row["user_email"], "data": json.loads(row["data"])} if row else None


def list_tracks_for_user(user_email: str, limit: int = 50):
    if not connection._engine:
        return []
    with connection._engine.begin() as conn:
        rows = conn.execute(
            text("SELECT id, data FROM tracks WHERE user_email = :e ORDER BY updated_at DESC LIMIT :n"),
            {"e": user_email, "n": limit},
        ).mappings().all()
    return [{"id": r["id"], "data": json.loads(r["data"])} for r in rows]
