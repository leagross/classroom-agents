"""Lessons: intake diagnostic, lesson plans, sessions, the lesson list and the dashboard."""

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

import billing
import db
import diagnostic
import lesson_plan
import session_state
import syllabus
import track_service
import weak_spots
from agents import POOL, TEACHER
from routers.deps import ApiKey
from routers.deps import require_profile as _require_profile
from routers.rate_limit import HEAVY_CALL, MODEL_CALL
from services.session_repository import lesson_from_row

router = APIRouter()


class CreateSessionRequest(BaseModel):
    topic: str
    pool_keys: list[str] | None = None  # exactly 2 keys from POOL, or None for auto-selection
    plan: dict | None = None  # an approved lesson plan from POST /api/lesson-plan; omit for a "review" session
    syllabus_id: str | None = None  # set together when starting a lesson picked from a syllabus
    syllabus_lesson_index: int | None = None


class LessonPlanRequest(BaseModel):
    topic: str
    pool_keys: list[str] | None = None
    profile: dict | None = None  # stage 1's output; required to build a plan


class DiagnosticRequest(BaseModel):
    topic: str


class DiagnosticGradeRequest(BaseModel):
    answers: list  # option index per question, null where unanswered


@router.post("/api/intake/diagnostic", dependencies=[MODEL_CALL])
def start_diagnostic(req: DiagnosticRequest, x_anthropic_key: str | None = ApiKey):
    """1.3: a short quiz that places the student when they aren't sure of
    their own level. The right answers stay on the server."""
    if not req.topic.strip():
        raise HTTPException(status_code=422, detail="חסר נושא ללימוד.")
    try:
        return diagnostic.generate_diagnostic(req.topic.strip(), api_key=x_anthropic_key)
    except diagnostic.DiagnosticGenerationError as e:
        raise HTTPException(status_code=502, detail=str(e))


@router.post("/api/intake/diagnostic/{diagnostic_id}/grade")
def grade_diagnostic(diagnostic_id: str, req: DiagnosticGradeRequest):
    try:
        return diagnostic.grade_diagnostic(diagnostic_id, req.answers)
    except diagnostic.UnknownDiagnosticError:
        raise HTTPException(status_code=404, detail="הבוחן הזה כבר נבדק או שפג תוקפו. התחל בוחן חדש.")
    except diagnostic.InvalidAnswersError as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.get("/api/agents")
def list_agents():
    return {
        "teacher": {"key": TEACHER.key, "name": TEACHER.display_name, "color": TEACHER.color},
        "pool": [{"key": a.key, "name": a.display_name, "color": a.color} for a in POOL],
    }


@router.post("/api/lesson-plan", dependencies=[HEAVY_CALL])
def create_lesson_plan(req: LessonPlanRequest, x_anthropic_key: str | None = ApiKey):
    """Preview-only: generates a lesson plan for the user to approve or
    regenerate before any session/DB row exists. Creating the actual session
    (POST /api/session) with the approved plan attached is a separate step."""
    try:
        pool = session_state.resolve_pool(req.topic, req.pool_keys)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    profile = _require_profile(req.topic, req.profile)
    try:
        plan = lesson_plan.generate_lesson_plan(req.topic, pool, api_key=x_anthropic_key, profile=profile)
    except lesson_plan.LessonPlanGenerationError as e:
        raise HTTPException(status_code=502, detail=str(e))
    return {"plan": plan, "pool": [{"key": a.key, "name": a.display_name, "color": a.color} for a in pool]}


@router.post("/api/session")
def create_session(req: CreateSessionRequest, request: Request):
    user = request.session.get("user")
    user_email = user["email"] if user else None
    billing.check_lesson_quota(user_email)
    try:
        session = session_state.create_session(
            req.topic, pool_keys=req.pool_keys, user_email=user_email, plan=req.plan,
            syllabus_id=req.syllabus_id, syllabus_lesson_index=req.syllabus_lesson_index,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if req.syllabus_id is not None and req.syllabus_lesson_index is not None:
        try:
            syllabus.mark_lesson_started(req.syllabus_id, req.syllabus_lesson_index, session.id)
        except KeyError:
            pass  # the syllabus itself is gone (e.g. DB-less restart) — the lesson still works standalone
    return {
        "session_id": session.id,
        "topic": session.topic,
        "pool": [{"key": a.key, "name": a.display_name, "color": a.color} for a in session.pool],
        "plan": session.lesson.plan,
        "awaiting_user": session.lesson.autoplay_paused,
    }


@router.get("/api/session/{session_id}")
def get_session(session_id: str):
    """Fetch a lesson's full state (topic, pool, history) so the frontend can
    resume it — either a session still cached in this process, or one
    rehydrated from the DB (e.g. after a restart, or opened on another device
    for a logged-in user)."""
    try:
        session = session_state.get_session(session_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="session not found")
    return {
        "session_id": session.id,
        "topic": session.topic,
        "pool": [{"key": a.key, "name": a.display_name, "color": a.color} for a in session.pool],
        "history": [
            {
                "agent": m.display_name,
                "key": m.agent_key,
                "color": m.color,
                "text": m.content,
                "is_user": m.agent_key == "user",
            }
            for m in session.history
        ],
        "plan": session.lesson.plan,
        "activity_index": session.lesson.activity_index,
        "awaiting_user": session.lesson.autoplay_paused,
        "teacher_mode": session.lesson.mode.value,
        "syllabus_id": session.syllabus_id,
    }


@router.delete("/api/session/{session_id}")
def delete_session(session_id: str):
    """Removes a lesson from history (sidebar/dashboard) — in-memory cache
    and the DB row (messages cascade-delete with it). Idempotent: deleting
    an id that's already gone, or was never persisted, is not an error."""
    session_state.delete_session(session_id)
    return {"ok": True}


@router.get("/api/lessons")
def list_lessons(request: Request):
    user = request.session.get("user")
    if not user:
        raise HTTPException(status_code=401, detail="not signed in")
    lessons = db.list_lessons_for_user(user["email"])
    for lesson in lessons:
        lesson.pop("after_lesson", None)  # the submissions' text is for the lesson's own screen
    return {"lessons": lessons}


def _lesson_status(row: dict) -> str:
    """A "review" lesson has no defined end, so it's never in_progress/
    completed in the dashboard's sense — just its own thing.

    This used to be a fourth independent re-derivation of "where is this
    lesson", with its own boolean comparison. It now rebuilds the actual
    Lesson state machine from the row and asks it, so the dashboard can't
    disagree with the classroom about whether a lesson is finished."""
    if not row.get("plan"):
        return "review"
    return "completed" if lesson_from_row(row).is_complete() else "in_progress"


MAX_OPEN_GAPS = 8


def _after_summary(lesson: dict) -> dict | None:
    """How the stages after a lesson (questions, practice, homework) went, if the student got to the summary."""
    summary = (lesson.pop("after_lesson", None) or {}).get("summary")
    if not summary:
        return None
    return {"grade": summary.get("grade"), "practice_solved": summary.get("practice_solved"),
            "gaps": summary.get("gaps", []), "unclear": summary.get("unclear", [])}


def _track_weak_spots(email: str) -> list:
    out = []
    for record in track_service.owned_records(email):
        items = weak_spots.collect(record)
        if items:
            out.append({"track_id": record.id, "title": record.flow.track.title, "items": items})
    return out


@router.get("/api/dashboard")
def get_dashboard(request: Request):
    """Aggregate progress view for a signed-in user: how many lessons/
    syllabi they've completed or are mid-way through, and which topics
    they've covered — built from the same rows /api/lessons and /api/syllabi
    already expose, just summarized."""
    user = request.session.get("user")
    if not user:
        raise HTTPException(status_code=401, detail="not signed in")
    email = user["email"]

    lessons = db.list_lessons_for_user(email, limit=100)
    for lesson in lessons:
        lesson["status"] = _lesson_status(lesson)
        lesson.pop("plan", None)  # the full plan isn't needed by the dashboard view
        lesson["after"] = _after_summary(lesson)

    syllabi = db.list_syllabi_for_user(email, limit=50)
    syllabus_summaries = [
        {
            "id": s["id"],
            "topic": s["topic"],
            "total_lessons": len(s["lessons"]),
            "completed_lessons": sum(1 for l in s["lessons"] if l["status"] == "completed"),
        }
        for s in syllabi
    ]

    grades = [l["after"]["grade"] for l in lessons if l["after"] and l["after"]["grade"] is not None]
    open_gaps = []
    for l in lessons:  # newest first
        if l["after"]:
            open_gaps += [{"topic": l["topic"], "kind": "homework", "text": t} for t in l["after"]["gaps"]]
            open_gaps += [{"topic": l["topic"], "kind": "question", "text": t} for t in l["after"]["unclear"]]

    return {
        "graded_lessons": len(grades),
        "average_grade": round(sum(grades) / len(grades)) if grades else None,
        "open_gaps": open_gaps[:MAX_OPEN_GAPS],
        "track_weak_spots": _track_weak_spots(email),
        "total_lessons": len(lessons),
        "completed_lessons": sum(1 for l in lessons if l["status"] == "completed"),
        "in_progress_lessons": sum(1 for l in lessons if l["status"] == "in_progress"),
        "topics_covered": sorted({l["topic"] for l in lessons}),
        "syllabi": syllabus_summaries,
        "recent_lessons": lessons[:10],
    }
