"""Stages 4-7 of a lesson, over HTTP. The logic is in after_lesson.py."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

import after_lesson
import session_state
import usage
from domain.state_machine import InvalidStateTransitionError
from routers.deps import ApiKey
from routers.rate_limit import MODEL_CALL

router = APIRouter()


class Text(BaseModel):
    text: str


class Understood(BaseModel):
    understood: bool


def _act(session_id: str, action=None):
    """Run one step on the session, charge it to the lesson and save."""
    try:
        session = session_state.get_session(session_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="session not found")
    if action is None:
        return {"after": after_lesson.public_view(session)}
    try:
        with usage.measure() as meter:
            try:
                after_lesson.start(session)
                action(session)
            finally:
                session.usage.add(meter)  # a failed call was still paid for
                session_state.repository.save(session)
    except InvalidStateTransitionError as e:
        raise HTTPException(status_code=409, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except after_lesson.AfterLessonError as e:
        raise HTTPException(status_code=502, detail=str(e))
    return {"after": after_lesson.public_view(session)}


@router.get("/api/session/{session_id}/after")
def get_after(session_id: str):
    return _act(session_id)


@router.post("/api/session/{session_id}/after/start")
def start(session_id: str):
    return _act(session_id, lambda s: None)


@router.post("/api/session/{session_id}/after/question", dependencies=[MODEL_CALL])
def question(session_id: str, req: Text, x_anthropic_key: str | None = ApiKey):
    return _act(session_id, lambda s: after_lesson.ask(s, req.text, x_anthropic_key))


@router.post("/api/session/{session_id}/after/understood", dependencies=[MODEL_CALL])
def understood(session_id: str, req: Understood, x_anthropic_key: str | None = ApiKey):
    return _act(session_id, lambda s: after_lesson.understood(s, req.understood, x_anthropic_key))


@router.post("/api/session/{session_id}/after/practice", dependencies=[MODEL_CALL])
def practice(session_id: str, x_anthropic_key: str | None = ApiKey):
    return _act(session_id, lambda s: after_lesson.end_questions(s, x_anthropic_key))


@router.post("/api/session/{session_id}/after/attempt", dependencies=[MODEL_CALL])
def attempt(session_id: str, req: Text, x_anthropic_key: str | None = ApiKey):
    return _act(session_id, lambda s: after_lesson.attempt(s, req.text, x_anthropic_key))


@router.post("/api/session/{session_id}/after/feedback", dependencies=[MODEL_CALL])
def feedback(session_id: str, x_anthropic_key: str | None = ApiKey):
    return _act(session_id, lambda s: after_lesson.give_feedback(s, x_anthropic_key))


@router.post("/api/session/{session_id}/after/homework", dependencies=[MODEL_CALL])
def homework(session_id: str, req: Text, x_anthropic_key: str | None = ApiKey):
    return _act(session_id, lambda s: after_lesson.submit_homework(s, req.text, x_anthropic_key))


@router.post("/api/session/{session_id}/after/finish")
def finish(session_id: str):
    return _act(session_id, after_lesson.finish)
