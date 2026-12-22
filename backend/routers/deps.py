"""Helpers shared by the route modules."""

from fastapi import Depends, Header, HTTPException

from domain.learner import InvalidProfileError, LearnerProfile
from domain.phases.intake import IntakeFlow, IntakeState

INTAKE_MISSING = {
    IntakeState.CHOOSING_TOPIC: "חסר נושא ללימוד.",
    IntakeState.GATHERING_CONTEXT: "חסר מידע על התלמיד: כמה זמן יש לו, ולאיזה עומק הוא רוצה להגיע.",
    IntakeState.DIAGNOSING_LEVEL: "חסרה רמת פתיחה — צריך לבחור רמה, או לעשות את בוחן האבחון הקצר.",
}


def require_profile(topic: str, raw: dict | None) -> LearnerProfile:
    """Stage 1 is a gate, not a suggestion: a plan or syllabus is only built
    once intake has reached READY. The position is read by IntakeFlow (so
    "what's still missing" has one definition), the values are validated by
    LearnerProfile."""
    data = {**(raw or {}), "topic": topic}
    flow = IntakeFlow.from_partial(data)
    if not flow.is_done():
        raise HTTPException(status_code=422, detail=INTAKE_MISSING[flow.state])
    try:
        return LearnerProfile.from_dict(data)
    except InvalidProfileError as e:
        raise HTTPException(status_code=422, detail=f"פרופיל התלמיד לא תקין: {e}")


def anthropic_key(x_anthropic_key: str | None = Header(default=None)) -> str | None:
    """The caller's own Anthropic key, from the X-Anthropic-Key header.

    The one place that reads it. It is only handed on to the model call: never
    stored, never logged. A blank header counts as no key."""
    return (x_anthropic_key or "").strip() or None


ApiKey = Depends(anthropic_key)
