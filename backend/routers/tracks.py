"""Tracks: multi-course learning paths, their project, units and discussions."""

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

import billing
import catalog
import cost_estimate
import track_service
import weak_spots
from lesson_plan import LessonPlanGenerationError
from routers.deps import ApiKey
from routers.rate_limit import HEAVY_CALL, MODEL_CALL
from routers.deps import require_profile as _require_profile
from domain.learner import LearnerProfile
from domain.project_work import ProjectWorkError
from domain.state_machine import InvalidStateTransitionError
from track_builder import TrackBuildError
from upload_check import NotTextError
from unit_discussion import DiscussionError

router = APIRouter()


class TrackDraftRequest(BaseModel):
    goal: str
    profile: dict | None = None
    sources: list | None = None  # [{"url", "title"}] found by the client's own research
    uploads: list | None = None  # [{"id", "title"}]
    sub_topics: list | None = None  # from /api/track/analyze, when the client searched by them
    prerequisites: list | None = None


class TrackRejectRequest(BaseModel):
    feedback: str


def _user_email(request: Request):
    user = request.session.get("user")
    return user["email"] if user else None


def _track_or_404(track_id: str, request: Request):
    try:
        return track_service.get(track_id, _user_email(request))
    except KeyError:
        raise HTTPException(status_code=404, detail="track not found")


def _track_error(e: TrackBuildError):
    return HTTPException(status_code=502, detail={"message": str(e), "issues": e.issues})


@router.get("/api/track/estimate")
def estimate_track_cost(minutes: int, uploads: int = 0):
    """A price range before anything is built. No model call, so no key and no limit."""
    if minutes < 30:
        raise HTTPException(status_code=422, detail="תקציב הזמן קטן מדי להערכה.")
    return cost_estimate.estimate(minutes, max(0, min(uploads, 20)))


@router.post("/api/track/analyze", dependencies=[MODEL_CALL])
def analyze_track_goal(req: TrackDraftRequest, x_anthropic_key: str | None = ApiKey):
    """2.1 on its own, so the client can research sources per sub-topic before
    the track is built."""
    profile = _require_profile(req.goal, req.profile)
    try:
        topics, prerequisites = track_service.analyze_goal(req.goal.strip(), profile, x_anthropic_key)
    except TrackBuildError as e:
        raise _track_error(e)
    return {"sub_topics": topics, "prerequisites": prerequisites}


@router.post("/api/track/draft", dependencies=[HEAVY_CALL])
def draft_track(req: TrackDraftRequest, request: Request, x_anthropic_key: str | None = ApiKey):
    """Stage 2.1-2.5: build a reviewed track and stop at approval."""
    if not req.goal.strip():
        raise HTTPException(status_code=422, detail="חסרה מטרה ללימוד.")
    profile = _require_profile(req.goal, req.profile)
    try:
        record = track_service.draft(req.goal, profile, _user_email(request), sources=req.sources,
                                     uploads=req.uploads, api_key=x_anthropic_key,
                                     sub_topics=req.sub_topics, prerequisites=req.prerequisites)
    except TrackBuildError as e:
        raise _track_error(e)
    except NotTextError as e:  # refused before any model call, so it costs nothing
        raise HTTPException(status_code=422, detail=str(e))
    return record.to_dict()


@router.get("/api/tracks")
def list_tracks(request: Request, ids: str = ""):
    """The student's tracks. `ids` is a comma-separated list the browser remembers."""
    wanted = [i for i in ids.split(",") if i.strip()]
    return {"tracks": track_service.list_for(_user_email(request), wanted)}


@router.get("/api/track/{track_id}")
def get_track(track_id: str, request: Request):
    record = _track_or_404(track_id, request)
    return {**record.to_dict(), "catalog_status": catalog.status(record.catalog_id)}


@router.post("/api/track/{track_id}/approve")
def approve_track(track_id: str, request: Request):
    record = _track_or_404(track_id, request)
    try:
        track_service.approve(record)
        catalog.auto_share(record)
        return record.to_dict()
    except InvalidStateTransitionError as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.post("/api/track/{track_id}/edit", dependencies=[HEAVY_CALL])
def edit_track_route(track_id: str, req: TrackRejectRequest, request: Request,
                     x_anthropic_key: str | None = ApiKey):
    """Change an existing track (before or after approval) from the student's
    instruction, touching only what the instruction concerns."""
    if not req.feedback.strip():
        raise HTTPException(status_code=422, detail="צריך לכתוב מה לשנות.")
    record = _track_or_404(track_id, request)
    profile = LearnerProfile.from_dict(record.profile)
    try:
        return track_service.edit(record, req.feedback.strip(), profile, api_key=x_anthropic_key).to_dict()
    except (InvalidStateTransitionError, ProjectWorkError) as e:
        raise HTTPException(status_code=409, detail=str(e))
    except TrackBuildError as e:
        raise _track_error(e)


class ProjectRequest(BaseModel):
    feedback: str = ""


@router.post("/api/track/{track_id}/project", dependencies=[HEAVY_CALL])
def define_track_project(track_id: str, req: ProjectRequest, request: Request,
                         x_anthropic_key: str | None = ApiKey):
    """2.6: design the project that spans the approved track, or revise it."""
    record = _track_or_404(track_id, request)
    profile = LearnerProfile.from_dict(record.profile)
    try:
        return track_service.define_project(record, profile, x_anthropic_key, req.feedback.strip()).to_dict()
    except InvalidStateTransitionError as e:
        raise HTTPException(status_code=409, detail=str(e))
    except TrackBuildError as e:
        raise _track_error(e)


@router.post("/api/track/{track_id}/project/approve")
def approve_track_project(track_id: str, request: Request):
    record = _track_or_404(track_id, request)
    try:
        return track_service.approve_project(record).to_dict()
    except InvalidStateTransitionError as e:
        raise HTTPException(status_code=409, detail=str(e))


class SubmissionRequest(BaseModel):
    text: str


@router.post("/api/track/{track_id}/project/start")
def start_track_project(track_id: str, request: Request):
    record = _track_or_404(track_id, request)
    try:
        return track_service.start_project_work(record).to_dict()
    except InvalidStateTransitionError as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.post("/api/track/{track_id}/project/stage/{index}/submit", dependencies=[MODEL_CALL])
def submit_project_stage(track_id: str, index: int, req: SubmissionRequest, request: Request,
                         x_anthropic_key: str | None = ApiKey):
    record = _track_or_404(track_id, request)
    profile = LearnerProfile.from_dict(record.profile)
    try:
        return track_service.submit_stage(record, index, req.text, profile, x_anthropic_key).to_dict()
    except ProjectWorkError as e:
        raise HTTPException(status_code=409, detail=str(e))
    except TrackBuildError as e:
        raise _track_error(e)


class QuizAnswers(BaseModel):
    answers: list


def _unit_call(track_id: str, unit_id: str, request: Request, fn):
    record = _track_or_404(track_id, request)
    try:
        return fn(record)
    except KeyError:
        raise HTTPException(status_code=404, detail="unit not found")
    except (InvalidStateTransitionError, ProjectWorkError) as e:
        raise HTTPException(status_code=409, detail=str(e))
    except (ValueError, DiscussionError) as e:
        raise HTTPException(status_code=422, detail=str(e))
    except TrackBuildError as e:
        raise _track_error(e)


class DiscussionMessage(BaseModel):
    text: str


@router.post("/api/track/{track_id}/unit/{unit_id}/discussion/open", dependencies=[MODEL_CALL])
def open_track_discussion(track_id: str, unit_id: str, request: Request,
                          x_anthropic_key: str | None = ApiKey):
    return _unit_call(track_id, unit_id, request,
                      lambda r: track_service.open_unit_discussion(r, unit_id, x_anthropic_key))


@router.post("/api/track/{track_id}/unit/{unit_id}/discussion/message", dependencies=[MODEL_CALL])
def post_track_discussion(track_id: str, unit_id: str, req: DiscussionMessage, request: Request,
                          x_anthropic_key: str | None = ApiKey):
    return _unit_call(track_id, unit_id, request,
                      lambda r: track_service.post_discussion_message(r, unit_id, req.text, x_anthropic_key))


@router.post("/api/track/{track_id}/unit/{unit_id}/classroom", dependencies=[HEAVY_CALL])
def open_track_classroom(track_id: str, unit_id: str, request: Request,
                         x_anthropic_key: str | None = ApiKey):
    """Enter the live classroom for this unit. The client then loads the
    session like any saved lesson (GET /api/session/{id})."""
    email = _user_email(request)

    def open_it(record):
        if not track_service.has_unit_classroom(record, unit_id):
            billing.check_lesson_quota(email)  # a new lesson counts; returning to one doesn't
        try:
            session = track_service.open_unit_classroom(record, unit_id, email, x_anthropic_key)
        except LessonPlanGenerationError as e:
            raise HTTPException(status_code=502, detail=str(e))
        return {"session_id": session.id}

    return _unit_call(track_id, unit_id, request, open_it)


@router.post("/api/track/{track_id}/advice/{index}", dependencies=[HEAVY_CALL])
def apply_track_advice(track_id: str, index: int, request: Request, x_anthropic_key: str | None = ApiKey):
    """The student picked one of the advisor's options for the plan."""
    record = _track_or_404(track_id, request)
    try:
        return track_service.apply_advice(record, index, x_anthropic_key).to_dict()
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except (InvalidStateTransitionError, ProjectWorkError) as e:
        raise HTTPException(status_code=409, detail=str(e))
    except TrackBuildError as e:
        raise _track_error(e)


@router.get("/api/track/{track_id}/weak-spots")
def get_weak_spots(track_id: str, request: Request):
    """What the student has not got right yet, across the whole track."""
    return {"items": weak_spots.collect(_track_or_404(track_id, request))}


@router.get("/api/track/{track_id}/unit/{unit_id}")
def get_track_unit(track_id: str, unit_id: str, request: Request):
    return _unit_call(track_id, unit_id, request, lambda r: track_service.unit_view(r, unit_id))


@router.post("/api/track/{track_id}/unit/{unit_id}/content", dependencies=[HEAVY_CALL])
def generate_track_unit(track_id: str, unit_id: str, request: Request,
                        x_anthropic_key: str | None = ApiKey):
    """Write the unit's readings, quiz and project brief (once)."""
    def write(record):
        unit = track_service.generate_unit(record, unit_id, x_anthropic_key)
        catalog.auto_share(record, refresh_only=True)
        return unit

    return _unit_call(track_id, unit_id, request, write)


@router.post("/api/track/{track_id}/unit/{unit_id}/quiz")
def grade_track_unit_quiz(track_id: str, unit_id: str, req: QuizAnswers, request: Request):
    return _unit_call(track_id, unit_id, request, lambda r: track_service.grade_unit_quiz(r, unit_id, req.answers))
