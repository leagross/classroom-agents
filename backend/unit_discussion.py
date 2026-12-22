"""The discussion at the end of a unit: pinned to the unit's topic.

It is a study tool, not open chat. Each student message is first checked
against the topic by a cheap gate; a message that is off-topic gets a fixed
reply, no model answer, and is not added to the discussion. On-topic
messages get the teacher's answer, fact-checked like everything the teacher
says, and a reaction from one of the classroom students.

Replies are produced before anything is stored, so a failure in the middle
leaves the discussion as it was.
"""

import json
import random

from agent_calls import MODEL, call_agent, get_client
from agents import DISCUSSION_GATE_SYSTEM_PROMPT, DISCUSSION_OPENER_INSTRUCTION, POOL, TEACHER
from domain.teacher_actions import MAX_VERIFY_RETRIES, VERIFIER_MODEL, teaching_contract_for, verify_answer
from json_utils import extract_json
from track_builder import TrackBuildError

MAX_MESSAGE_CHARS = 1000
MAX_STUDENT_MESSAGES = 25
STUDY_EXCERPT_CHARS = 4000
HISTORY_LINES = 12

OFF_TOPIC_REPLY = (
    "הדיון הזה עוסק רק בנושא: ״{topic}״. ההודעה שלך נראית לי מחוץ לנושא, ולכן לא עניתי עליה. "
    "אפשר לשאול כאן על הנושא או על החומר שבו."
)
LIMIT_REPLY = "הדיון הגיע למספר ההודעות המרבי. אפשר לעבור ליחידה הבאה או לחזור לקרוא את החומר."


class DiscussionError(Exception):
    pass


def study_text(content: dict) -> str:
    return "\n\n".join(r["text"] for r in content["readings"].values() if r.get("text"))[:STUDY_EXCERPT_CHARS]


def _instruction(topic: str, unit, content: dict, learner) -> str:
    return (
        f"נושא הדיון: {topic}\nמטרת היחידה: {unit.goal}\n"
        "ענה רק בהקשר לנושא הדיון ולחומר היחידה. אל תיכנס לנושאים אחרים.\n"
        f"חומר היחידה (תמצית):\n{study_text(content) or '(אין טקסט כתוב; הסתמך על מטרת היחידה)'}\n\n"
        + teaching_contract_for(learner) + "\n"
    )


def _verified_teacher_reply(transcript, topic, unit, content, learner, extra, api_key) -> str:
    instruction = _instruction(topic, unit, content, learner) + extra
    text = call_agent(TEACHER, transcript, extra_instruction=instruction, api_key=api_key)
    for _ in range(MAX_VERIFY_RETRIES):
        ok, reason = verify_answer(topic, text, api_key=api_key)
        if ok:
            return text
        text = call_agent(
            TEACHER, transcript, api_key=api_key,
            extra_instruction=instruction + f"שים לב: הניסיון הקודם הכיל טעות עובדתית ({reason}). תקן אותה. ")
    print("[discussion] verification retries exhausted; delivering last attempt")
    return text


def _on_topic(topic: str, unit, text: str, api_key) -> bool:
    request = f"נושא הדיון: {topic}\nמטרת היחידה: {unit.goal}\n\nהודעת התלמיד:\n{text}"
    for _ in range(2):
        response = get_client(api_key).messages.create(
            model=VERIFIER_MODEL, max_tokens=100, system=DISCUSSION_GATE_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": request}])
        raw = "".join(b.text for b in response.content if b.type == "text").strip()
        try:
            value = extract_json(raw)["on_topic"]
            if isinstance(value, bool):
                return value
        except (json.JSONDecodeError, ValueError, TypeError, KeyError):
            pass
    # Neither guess is safe: letting everything through defeats the gate,
    # blocking everything makes the discussion unusable.
    raise TrackBuildError("לא הצלחתי לבדוק אם ההודעה קשורה לנושא. נסה לנסח שוב")


def _transcript(messages: list, new: str | None = None) -> str:
    lines = [f"{m['name']}: {m['text']}" for m in messages[-HISTORY_LINES:]]
    if new is not None:
        lines.append(f"תלמיד: {new}")
    return "\n".join(lines)


def discussion_component(unit):
    for c in unit.components:
        if c.kind.value == "discussion":
            return c
    raise DiscussionError("אין דיון ביחידה הזו")


def open_discussion(unit, content: dict, learner, api_key=None) -> dict:
    """Idempotent: an opened discussion is returned as it is."""
    existing = content.get("discussion")
    if existing:
        return existing
    topic = discussion_component(unit).topic
    opener = _verified_teacher_reply(
        f"נושא הדיון: {topic}", topic, unit, content, learner, DISCUSSION_OPENER_INSTRUCTION, api_key)
    content["discussion"] = {
        "messages": [{"role": "teacher", "name": TEACHER.display_name, "text": opener}],
        "student_messages": 0,
    }
    return content["discussion"]


def post_message(unit, content: dict, learner, text: str, api_key=None) -> dict:
    """Returns {"accepted": bool, "notice": str|None, "added": [messages]}."""
    discussion = content.get("discussion")
    if not discussion:
        raise DiscussionError("הדיון עוד לא נפתח")
    text = text.strip()
    if not text:
        raise DiscussionError("ההודעה ריקה")
    if len(text) > MAX_MESSAGE_CHARS:
        raise DiscussionError(f"ההודעה ארוכה מדי (עד {MAX_MESSAGE_CHARS} תווים)")
    if discussion["student_messages"] >= MAX_STUDENT_MESSAGES:
        return {"accepted": False, "notice": LIMIT_REPLY, "added": []}
    topic = discussion_component(unit).topic
    if not _on_topic(topic, unit, text, api_key):
        return {"accepted": False, "notice": OFF_TOPIC_REPLY.format(topic=topic), "added": []}

    transcript = _transcript(discussion["messages"], text)
    teacher = _verified_teacher_reply(transcript, topic, unit, content, learner, "", api_key)
    peer_agent = random.choice(POOL)
    peer = call_agent(
        peer_agent, transcript + f"\nהמורה: {teacher}",
        extra_instruction=f"אתה מגיב בדיון על הנושא ״{topic}״ בלבד, בקצרה (משפט או שניים). ", api_key=api_key)
    added = [
        {"role": "student", "name": "אתה", "text": text},
        {"role": "teacher", "name": TEACHER.display_name, "text": teacher},
        {"role": "peer", "name": peer_agent.display_name, "text": peer},
    ]
    discussion["messages"].extend(added)
    discussion["student_messages"] += 1
    return {"accepted": True, "notice": None, "added": added}
