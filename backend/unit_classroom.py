"""Taking a track unit into the live classroom.

The classroom teaches from a lesson plan, so the link between the two is the
plan: it is written with the unit's goal, what the student read, and the quiz
questions they got wrong. Nothing else about the classroom changes.
"""

import session_state
from domain.curriculum import ComponentKind, Unit
from domain.learner import LearnerProfile
from lesson_plan import generate_lesson_plan

MATERIAL_CHARS = 4000  # enough to plan from; the whole reading would cost on every retry


def lesson_context(unit: Unit, content: dict) -> str:
    """What the planner is told about this unit."""
    parts = [
        "השיעור הזה הוא תרגול בכיתה של יחידה שהתלמיד כבר למד. בנה את הפעילויות סביב החומר שלה: "
        "בדוק הבנה, תרגל ויישם, ואל תלמד מחדש הכל מההתחלה.",
        f"מטרת היחידה: {unit.goal}",
    ]
    material = "\n\n".join(r["text"] for r in content["readings"].values() if r.get("text"))
    if material:
        parts.append("החומר שהתלמיד קרא:\n" + material[:MATERIAL_CHARS])
    topics = [c.topic for c in unit.components if c.kind is ComponentKind.DISCUSSION and c.topic]
    if topics:
        parts.append("נושא הדיון של היחידה: " + "; ".join(topics))
    last = content["attempts"][-1] if content["attempts"] else None
    missed = [content["quiz"][i]["question"] for i in (last or {}).get("missed", [])]
    if missed:
        parts.append("שאלות שהתלמיד טעה בהן בבוחן, שכדאי לחזור עליהן:\n" + "\n".join(f"- {q}" for q in missed))
    return "\n\n".join(parts)


def existing_session(content: dict):
    """The classroom already opened for this unit, or None if it is gone."""
    session_id = content.get("classroom")
    if not session_id:
        return None
    try:
        return session_state.get_session(session_id)
    except KeyError:  # restarted without a database, or deleted from the lesson list
        return None


def open_session(unit: Unit, content: dict, learner: dict | None, user_email, api_key=None):
    pool = session_state.resolve_pool(unit.title)
    profile = LearnerProfile(**learner) if learner else None
    plan = generate_lesson_plan(unit.title, pool, api_key=api_key, profile=profile,
                                context=lesson_context(unit, content))
    session = session_state.create_session(
        unit.title, pool_keys=[a.key for a in pool], user_email=user_email, plan=plan)
    content["classroom"] = session.id
    return session
