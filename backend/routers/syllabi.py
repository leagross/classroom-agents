"""Syllabi: a broad topic broken into lessons, each planned when it starts."""

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

import db
import lesson_plan
import session_state
import syllabus
from domain.learner import LearnerProfile
from routers.deps import ApiKey
from routers.rate_limit import HEAVY_CALL, MODEL_CALL
from routers.deps import require_profile as _require_profile

router = APIRouter()


class SyllabusRequest(BaseModel):
    topic: str
    profile: dict | None = None


class CreateSyllabusRequest(BaseModel):
    topic: str
    lessons: list[dict]
    profile: dict | None = None


@router.post("/api/syllabus", dependencies=[HEAVY_CALL])
def create_syllabus_preview(req: SyllabusRequest, x_anthropic_key: str | None = ApiKey):
    """Preview-only, same spirit as POST /api/lesson-plan: breaks a broad
    topic into a lesson outline (title + summary each) for the user to
    approve or regenerate, before any syllabus/DB row exists. Each lesson's
    own full plan is generated separately, lazily, only once started."""
    profile = _require_profile(req.topic, req.profile)
    try:
        lessons = syllabus.generate_syllabus(req.topic, api_key=x_anthropic_key, profile=profile)
    except syllabus.SyllabusGenerationError as e:
        raise HTTPException(status_code=502, detail=str(e))
    return {"topic": req.topic, "lessons": lessons, "profile": profile.to_dict()}


@router.post("/api/syllabus/create")
def create_syllabus(req: CreateSyllabusRequest, request: Request):
    user = request.session.get("user")
    user_email = user["email"] if user else None
    profile = _require_profile(req.topic, req.profile)
    syl = syllabus.create_syllabus(req.topic, req.lessons, user_email=user_email, profile=profile.to_dict())
    return syl


@router.get("/api/syllabus/{syllabus_id}")
def get_syllabus(syllabus_id: str):
    try:
        return syllabus.get_syllabus(syllabus_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="syllabus not found")


@router.get("/api/syllabi")
def list_syllabi(request: Request):
    user = request.session.get("user")
    if not user:
        raise HTTPException(status_code=401, detail="not signed in")
    return {"syllabi": db.list_syllabi_for_user(user["email"])}


@router.post("/api/syllabus/{syllabus_id}/lesson/{lesson_index}/plan", dependencies=[HEAVY_CALL])
def create_syllabus_lesson_plan(
    syllabus_id: str, lesson_index: int, x_anthropic_key: str | None = ApiKey
):
    """Generates (preview-only, like POST /api/lesson-plan) the full 5-stage
    plan for one specific lesson in a syllabus — only called when the
    student actually starts that lesson, not when the syllabus itself was
    created."""
    try:
        syl = syllabus.get_syllabus(syllabus_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="syllabus not found")
    if not (0 <= lesson_index < len(syl["lessons"])):
        raise HTTPException(status_code=404, detail="lesson index out of range")

    lesson = syl["lessons"][lesson_index]
    combined_topic = f"{syl['topic']} — {lesson['title']}"
    try:
        pool = session_state.resolve_pool(combined_topic, None)
        # The profile the syllabus was built for, so this lesson — generated
        # now, possibly days after the syllabus — is written for that same
        # student. A syllabus from before intake existed has none.
        stored = syl.get("profile")
        profile = LearnerProfile.from_dict({**stored, "topic": combined_topic}) if stored else None
        plan = lesson_plan.generate_lesson_plan(combined_topic, pool, api_key=x_anthropic_key, profile=profile)
    except lesson_plan.LessonPlanGenerationError as e:
        raise HTTPException(status_code=502, detail=str(e))
    return {
        "topic": combined_topic,
        "plan": plan,
        "pool": [{"key": a.key, "name": a.display_name, "color": a.color} for a in pool],
    }
