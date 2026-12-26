"""The shared course catalog: published courses, stored whole as JSON."""

import json

from sqlalchemy import text

from db import connection


def save_catalog_entry(entry_id: str, data: dict):
    if not connection._engine:
        return
    with connection._engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO course_catalog (id, data) VALUES (:id, :data) "
                "ON CONFLICT (id) DO UPDATE SET data = :data, updated_at = now()"
            ),
            {"id": entry_id, "data": json.dumps(data, ensure_ascii=False)},
        )


def load_catalog_entry(entry_id: str):
    if not connection._engine:
        return None
    with connection._engine.begin() as conn:
        row = conn.execute(text("SELECT data FROM course_catalog WHERE id = :id"), {"id": entry_id}).mappings().first()
    return json.loads(row["data"]) if row else None


def list_catalog_entries(limit: int = 200):
    if not connection._engine:
        return []
    with connection._engine.begin() as conn:
        rows = conn.execute(
            text("SELECT data FROM course_catalog ORDER BY updated_at DESC LIMIT :n"), {"n": limit}
        ).mappings().all()
    return [json.loads(r["data"]) for r in rows]


def delete_catalog_entry(entry_id: str):
    if not connection._engine:
        return
    with connection._engine.begin() as conn:
        conn.execute(text("DELETE FROM course_catalog WHERE id = :id"), {"id": entry_id})
