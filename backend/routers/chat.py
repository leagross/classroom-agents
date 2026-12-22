"""The live lesson: messages (plain and streamed), continuing, slides, quiz and flashcards."""

import json
import time

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

import flashcards
import orchestrator
import quiz
import session_state
import slides
from agent_calls import TEACHER_REPLAY_DELAY, word_chunks
from routers.deps import ApiKey
from routers.rate_limit import MODEL_CALL

router = APIRouter()


ALLOWED_IMAGE_TYPES = {"image/png", "image/jpeg", "image/webp", "image/gif"}


MAX_IMAGE_BYTES = 5 * 1024 * 1024  # 5MB decoded


def _sse(events):
    """Adapter from the orchestrator's event generator to the SSE wire
    format. Pacing lives here, not in the pipeline: a 'start' event marked
    replay=True is already-generated text (the verified teacher), so it's
    delivered word by word to read like live typing. Non-streaming callers
    of the same pipeline pay none of this."""
    paced = False
    for event in events:
        if event.get("type") == "start":
            paced = bool(event.get("replay"))
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
        elif event.get("type") == "token" and paced:
            for chunk in word_chunks(event["text"]):
                yield f"data: {json.dumps({'type': 'token', 'text': chunk}, ensure_ascii=False)}\n\n"
                time.sleep(TEACHER_REPLAY_DELAY)
        else:
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


class ImageAttachment(BaseModel):
    media_type: str
    data: str  # base64, no "data:...;base64," prefix


class MessageRequest(BaseModel):
    session_id: str
    text: str
    image: ImageAttachment | None = None


def _validate_image(image: ImageAttachment | None):
    if not image:
        return
    if image.media_type not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(status_code=400, detail="סוג קובץ לא נתמך. אפשר PNG, JPEG, WEBP או GIF.")
    # base64 expands size by ~4/3; estimate the decoded size without actually decoding.
    approx_decoded_bytes = len(image.data) * 3 / 4
    if approx_decoded_bytes > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=400, detail="הקובץ גדול מדי (מקסימום 5MB).")


def _image_dict(image: ImageAttachment | None) -> dict | None:
    return {"media_type": image.media_type, "data": image.data} if image else None


@router.post("/api/message", dependencies=[MODEL_CALL])
def send_message(req: MessageRequest, x_anthropic_key: str | None = ApiKey):
    _validate_image(req.image)
    try:
        session = session_state.get_session(req.session_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="session not found")

    # Same pipeline as the SSE route below, just drained to a list — so a
    # plan-driven lesson advances identically on both, which was the bug
    # this rewrite set out to remove.
    try:
        replies = orchestrator.handle_user_message(
            session, req.text, api_key=x_anthropic_key, image=_image_dict(req.image)
        )
    except RuntimeError as e:
        raise HTTPException(status_code=502, detail=str(e))
    return {
        "replies": [
            {"agent": m.display_name, "key": m.agent_key, "color": m.color, "text": m.content}
            for m in replies
        ]
    }


@router.post("/api/message/stream", dependencies=[MODEL_CALL])
def send_message_stream(req: MessageRequest, x_anthropic_key: str | None = ApiKey):
    """Server-Sent Events version of /api/message: each agent's reply is
    delivered as it's generated (word-by-word for the verified teacher,
    live model tokens for everyone else) instead of all at once at the end.

    Errors (missing/invalid key, etc.) are delivered as an SSE event with
    type "error" rather than an HTTP error status — by the time this starts
    streaming, the 200 response has already begun, so the status code can't
    change anymore. See orchestrator._guarded for why.

    The image attachment is validated eagerly (type/size), before the stream
    starts, since that check doesn't depend on the model and can still
    return a normal HTTP error status."""
    _validate_image(req.image)
    try:
        session = session_state.get_session(req.session_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="session not found")

    events = orchestrator.user_message_events(
        session, req.text, api_key=x_anthropic_key, image=_image_dict(req.image)
    )
    return StreamingResponse(
        _sse(events),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/api/session/{session_id}/continue/stream", dependencies=[MODEL_CALL])
def continue_lesson_stream(session_id: str, x_anthropic_key: str | None = ApiKey):
    """SSE, same event shape as /api/message/stream, but with no new user
    text — produces exactly one autonomous 'beat' of a plan-driven lesson.
    See orchestrator.autonomous_beat_events, which dispatches on the
    lesson's TeacherMode."""
    try:
        session = session_state.get_session(session_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="session not found")

    return StreamingResponse(
        _sse(orchestrator.autonomous_beat_events(session, api_key=x_anthropic_key)),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/api/session/{session_id}/slides/{activity_index}", dependencies=[MODEL_CALL])
def get_activity_slides(
    session_id: str, activity_index: int, x_anthropic_key: str | None = ApiKey
):
    """The slides that accompany one activity, built on first request and
    then cached on the session. Deliberately per-activity and lazy: a
    five-activity lesson the student leaves after the first one should not
    have paid for five decks up front."""
    try:
        session = session_state.get_session(session_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="session not found")

    # Whether a lesson projects slides is decided when its plan is approved
    # (plan["presentation"]), by the kind of lesson it is. A lesson that
    # doesn't use them must not be able to spend a model call on a deck.
    if not (session.lesson.plan or {}).get("presentation"):
        raise HTTPException(status_code=404, detail="this lesson has no presentation")

    activities = session.lesson.activities
    if not (0 <= activity_index < len(activities)):
        raise HTTPException(status_code=404, detail="activity index out of range")

    if activity_index in session.slides_by_activity:
        return {"slides": session.slides_by_activity[activity_index], "cached": True}

    try:
        built = slides.build_slides(session.topic, activities[activity_index], api_key=x_anthropic_key)
    except slides.SlideGenerationError as e:
        raise HTTPException(status_code=502, detail=str(e))
    session.slides_by_activity[activity_index] = built
    return {"slides": built, "cached": False}


@router.post("/api/session/{session_id}/quiz", dependencies=[MODEL_CALL])
def create_quiz(session_id: str, x_anthropic_key: str | None = ApiKey):
    try:
        session = session_state.get_session(session_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="session not found")

    if session.round_count < 1:
        raise HTTPException(status_code=400, detail="אין עדיין מספיק שיחה בשיעור כדי לבנות בוחן.")

    try:
        questions = quiz.generate_quiz(session, api_key=x_anthropic_key)
    except quiz.QuizGenerationError as e:
        raise HTTPException(status_code=502, detail=str(e))
    return {"questions": questions}


@router.post("/api/session/{session_id}/flashcards", dependencies=[MODEL_CALL])
def create_flashcards(session_id: str, x_anthropic_key: str | None = ApiKey):
    try:
        session = session_state.get_session(session_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="session not found")

    if session.round_count < 1:
        raise HTTPException(status_code=400, detail="אין עדיין מספיק שיחה בשיעור כדי לבנות כרטיסיות.")

    try:
        cards = flashcards.generate_flashcards(session, api_key=x_anthropic_key)
    except flashcards.FlashcardsGenerationError as e:
        raise HTTPException(status_code=502, detail=str(e))
    return {"cards": cards}
