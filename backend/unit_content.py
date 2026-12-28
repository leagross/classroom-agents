"""The material inside a unit: what the student reads, is quizzed on, and builds.

A reading with no link is written here, from the unit's goal, under the same
teaching rules as the live teacher (explain before showing, assume what the
student's profile says, explain every new term). Written text is fact-checked
by the same verifier the teacher uses; text that still fails after the
retries is kept but marked unverified, and the screen says so.

The quiz is written from the texts the student was given, so it can only ask
what was taught. The right answers stay on the server until a quiz is graded.
"""

import logging
import json

from agent_calls import MODEL, get_client
from agents import UNIT_PROJECT_BRIEF_SYSTEM_PROMPT, UNIT_QUIZ_SYSTEM_PROMPT, UNIT_READING_SYSTEM_PROMPT
from domain.curriculum import ComponentKind, Unit
from domain.teacher_actions import generate_verified, teaching_contract_for
from json_utils import extract_json
from track_builder import TrackBuildError
from upload_slices import relevant

log = logging.getLogger("unit_content")

READING_MAX_TOKENS = 3000
QUIZ_MAX_TOKENS = 2500
BRIEF_MAX_TOKENS = 1500
QUESTIONS = 4


def _text(response) -> str:
    return "".join(b.text for b in response.content if b.type == "text").strip()


def _call(system, user, max_tokens, api_key):
    return _text(get_client(api_key).messages.create(
        model=MODEL, max_tokens=max_tokens, system=system, messages=[{"role": "user", "content": user}]))


def write_reading(unit: Unit, component, learner: dict | None, api_key=None) -> dict:
    """Returns {"text", "verified"}."""
    others = "; ".join(c.title for c in unit.components if c is not component and c.kind.value in ("reading", "watching"))
    request = (
        f"יחידה: {unit.title}\nמטרה: {unit.goal}\nעומק: {unit.depth}\nכותרת הקריאה: {component.title}\n"
        f"אורך מבוקש: {max(component.minutes, 5)} דקות קריאה\nקריאות אחרות ביחידה: {others or 'אין'}"
    )
    system = UNIT_READING_SYSTEM_PROMPT + "\n\n" + teaching_contract_for(learner)
    def generate(note: str) -> str:
        text = _call(system, request + ("\n\n" + note if note else ""), READING_MAX_TOKENS, api_key)
        if not text and not note:
            raise TrackBuildError("לא נכתב טקסט לקריאה")
        return text  # an empty correction keeps the previous attempt

    result = generate_verified(generate, f"{unit.title}: {component.title}", api_key, recheck_last=True)
    return {"text": result.text, "verified": result.verified}


def write_quiz(unit: Unit, study_text: str, api_key=None) -> list:
    request = f"יחידה: {unit.title}\nמטרה: {unit.goal}\n\nחומר הלימוד:\n{study_text}"
    last_error = None
    for _ in range(2):
        raw = _call(UNIT_QUIZ_SYSTEM_PROMPT, request, QUIZ_MAX_TOKENS, api_key)
        try:
            questions = extract_json(raw)
            if not isinstance(questions, list) or len(questions) < 2:
                raise ValueError("expected a list of questions")
            clean = []
            for q in questions[:QUESTIONS]:
                options = [str(o) for o in q["options"]]
                idx = q["correct_index"]
                if len(options) < 2 or isinstance(idx, bool) or not isinstance(idx, int) or not 0 <= idx < len(options):
                    raise ValueError("bad question")
                clean.append({"question": str(q["question"]), "options": options, "correct_index": idx,
                              "explanation": str(q.get("explanation", ""))})
            return clean
        except (json.JSONDecodeError, ValueError, TypeError, KeyError, AttributeError) as e:
            last_error = e
            log.warning("[write_quiz] unusable reply (%s)", e, extra={"raw": raw[:300]})
    raise TrackBuildError(f"לא נכתב בוחן תקין: {last_error}")


def write_project_brief(unit: Unit, component, study_text: str, api_key=None) -> str:
    request = (f"יחידה: {unit.title}\nמטרה: {unit.goal}\nכותרת הפרויקטון: {component.title}\n"
               f"זמן מוקצה: {component.minutes} דקות\n\nמה שנלמד:\n{study_text[:6000]}")
    text = _call(UNIT_PROJECT_BRIEF_SYSTEM_PROMPT, request, BRIEF_MAX_TOKENS, api_key)
    if not text:
        raise TrackBuildError("לא נכתבו הנחיות לפרויקטון")
    return text


def build_unit_content(unit: Unit, learner: dict | None, uploads: list, api_key=None) -> dict:
    """Everything a unit needs. Nothing is returned if any part fails, so a
    unit is never shown half-written."""
    readings, study = {}, []
    upload_text = {u["id"]: u["text"] for u in uploads}
    for i, comp in enumerate(unit.components):
        if comp.kind not in (ComponentKind.READING, ComponentKind.WATCHING):
            continue
        key = str(i)
        if comp.upload_id:
            whole = upload_text.get(comp.upload_id, "")
            # Only the sections this unit is about, so that what the student reads
            # and what the quiz asks about are the same text.
            body = relevant(whole, f"{unit.title} {unit.goal} {comp.title}")
            readings[key] = {"kind": "upload", "text": body, "verified": None, "source_chars": len(whole)}
            study.append(body)
        elif comp.url:
            readings[key] = {"kind": "link", "text": "", "verified": None}
        else:
            written = write_reading(unit, comp, learner, api_key)
            readings[key] = {"kind": "written", **written}
            study.append(written["text"])
    study_text = "\n\n".join(study)
    # A unit made only of links has no text of ours to ask about; the quiz is
    # then written from the goal alone and is marked so.
    grounded = bool(study_text.strip())
    quiz = write_quiz(unit, study_text or f"(אין טקסט; נושא היחידה: {unit.goal})", api_key)
    briefs = {str(i): write_project_brief(unit, c, study_text, api_key)
              for i, c in enumerate(unit.components) if c.kind is ComponentKind.MINI_PROJECT}
    return {"readings": readings, "quiz": quiz, "quiz_grounded": grounded, "briefs": briefs, "attempts": []}


def public_view(unit: Unit, content: dict | None) -> dict:
    """What the client sees. The quiz's answers and explanations are left out."""
    out = {"id": unit.id, "title": unit.title, "goal": unit.goal, "generated": content is not None,
           "components": []}
    for i, c in enumerate(unit.components):
        item = {"index": i, "kind": c.kind.value, "title": c.title, "url": c.url, "topic": c.topic, "minutes": c.minutes}
        if content:
            if str(i) in content["readings"]:
                item["reading"] = content["readings"][str(i)]
            if str(i) in content["briefs"]:
                item["brief"] = content["briefs"][str(i)]
        out["components"].append(item)
    if content:
        out["quiz"] = [{"question": q["question"], "options": q["options"]} for q in content["quiz"]]
        out["quiz_grounded"] = content["quiz_grounded"]
        out["attempts"] = [{"score": a["score"], "total": a["total"]} for a in content["attempts"]]
        disc = content.get("discussion")
        out["discussion"] = None if not disc else {
            "messages": disc["messages"], "student_messages": disc["student_messages"]}
    return out


def grade_quiz(content: dict, answers: list) -> dict:
    quiz = content["quiz"]
    if not isinstance(answers, list) or len(answers) != len(quiz):
        raise ValueError("מספר התשובות לא תואם למספר השאלות")
    results, score, missed = [], 0, []
    for q, a in zip(quiz, answers):
        ok = isinstance(a, int) and not isinstance(a, bool) and a == q["correct_index"]
        score += ok
        if not ok:
            missed.append(len(results))
        results.append({"correct": ok, "correct_index": q["correct_index"], "explanation": q["explanation"]})
    content["attempts"].append({"score": score, "total": len(quiz), "missed": missed})
    return {"score": score, "total": len(quiz), "results": results}
