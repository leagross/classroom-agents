"""Lessons and their chat messages."""

import json

from sqlalchemy import text

from db import connection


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
    if not connection._engine:
        return
    with connection._engine.begin() as conn:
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
    if not connection._engine:
        return
    with connection._engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE lessons SET round_count = :rc, pool_turn_index = :pti, "
                "next_jester_round = :njr WHERE id = :id"
            ),
            {"rc": round_count, "pti": pool_turn_index, "njr": next_jester_round, "id": lesson_id},
        )


def delete_lesson(lesson_id: str):
    """Messages cascade-delete via the FK (ON DELETE CASCADE) on messages.lesson_id."""
    if not connection._engine:
        return
    with connection._engine.begin() as conn:
        conn.execute(text("DELETE FROM lessons WHERE id = :id"), {"id": lesson_id})


def update_lesson_plan_state(
    lesson_id: str,
    activity_index: int,
    autonomous_turns_used: int,
    awaiting_user: bool,
    teacher_mode: str | None = None,
    resume_mode: str | None = None,
    homework_delivered: bool = False,
    usage: dict | None = None,
    after_lesson: dict | None = None,
):
    """awaiting_user is still written even though teacher_mode now subsumes
    it, because it's read directly by main._lesson_status, the dashboard
    counts, list_lessons_for_user and the frontend."""
    if not connection._engine:
        return
    with connection._engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE lessons SET activity_index = :ai, autonomous_turns_used = :atu, "
                "awaiting_user = :au, teacher_mode = :tm, resume_mode = :rm, "
                "homework_delivered = :hd, usage = :usage, after_lesson = :after WHERE id = :id"
            ),
            {
                "ai": activity_index, "atu": autonomous_turns_used, "au": awaiting_user,
                "tm": teacher_mode, "rm": resume_mode, "hd": homework_delivered,
                "usage": json.dumps(usage) if usage else None,
                "after": json.dumps(after_lesson, ensure_ascii=False) if after_lesson else None,
                "id": lesson_id,
            },
        )


def insert_message(lesson_id: str, agent_key: str, display_name: str, color: str, content: str):
    if not connection._engine:
        return
    with connection._engine.begin() as conn:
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
    if not connection._engine:
        return []
    with connection._engine.begin() as conn:
        rows = conn.execute(
            text(
                """
                SELECT id, topic, round_count, created_at, plan, activity_index, awaiting_user, usage, after_lesson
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
            lesson["usage"] = json.loads(lesson["usage"]) if lesson.get("usage") else None
            lesson["after_lesson"] = json.loads(lesson["after_lesson"]) if lesson.get("after_lesson") else None
        return lessons


def load_lesson(lesson_id: str):
    if not connection._engine:
        return None
    with connection._engine.begin() as conn:
        row = conn.execute(
            text(
                "SELECT topic, pool_keys, round_count, pool_turn_index, next_jester_round, "
                "plan, activity_index, autonomous_turns_used, awaiting_user, "
                "teacher_mode, resume_mode, homework_delivered, "
                "syllabus_id, syllabus_lesson_index, usage, after_lesson "
                "FROM lessons WHERE id = :id"
            ),
            {"id": lesson_id},
        ).mappings().first()
        if not row:
            return None
        lesson = dict(row)
        lesson["plan"] = json.loads(lesson["plan"]) if lesson.get("plan") else None
        lesson["usage"] = json.loads(lesson["usage"]) if lesson.get("usage") else None
        lesson["after_lesson"] = json.loads(lesson["after_lesson"]) if lesson.get("after_lesson") else None
        return lesson


def count_lessons_this_month(user_email: str) -> int:
    if not connection._engine:
        return 0
    with connection._engine.begin() as conn:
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
    if not connection._engine:
        return []
    with connection._engine.begin() as conn:
        rows = conn.execute(
            text(
                "SELECT agent_key, display_name, color, content FROM messages "
                "WHERE lesson_id = :id ORDER BY id ASC"
            ),
            {"id": lesson_id},
        ).mappings().all()
        return [dict(r) for r in rows]
