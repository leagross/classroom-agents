"""Syllabi: a topic broken into lessons."""

import json

from sqlalchemy import text

from db import connection


def insert_syllabus(
    syllabus_id: str, topic: str, lessons: list, user_email: str | None = None, profile: dict | None = None
):
    if not connection._engine:
        return
    with connection._engine.begin() as conn:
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
    if not connection._engine:
        return
    with connection._engine.begin() as conn:
        conn.execute(
            text("UPDATE syllabi SET lessons = :lessons WHERE id = :id"),
            {"lessons": json.dumps(lessons, ensure_ascii=False), "id": syllabus_id},
        )


def load_syllabus(syllabus_id: str):
    if not connection._engine:
        return None
    with connection._engine.begin() as conn:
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
    if not connection._engine:
        return []
    with connection._engine.begin() as conn:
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
