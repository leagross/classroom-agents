"""What the student has not yet got right, gathered across the whole track.

Until now each unit knew only about itself: a quiz question missed in unit 3
or a gap found in the homework of its lesson was shown once and forgotten. This
reads those back from what is already stored, so they can be shown on the
course page and handed to the teacher when the next lesson is planned.

Nothing here is stored separately and nothing calls a model: it is derived
from the quiz attempts and the lesson sessions each time, so it can never
disagree with them.
"""

import unit_classroom

MAX_ITEMS = 8
KINDS = {"quiz": "שאלה בבוחן", "homework": "פער בשיעורי הבית", "question": "שאלה שלא הובנה עד הסוף"}


def _item(unit, kind: str, text: str) -> dict:
    return {"unit_id": unit.id, "unit_title": unit.title, "kind": kind, "label": KINDS[kind], "text": text}


def _from_quiz(unit, content: dict) -> list:
    """Only the latest attempt counts: a question answered right since is no longer a weak spot.
    Attempts stored before misses were recorded have nothing to give."""
    if not content["attempts"]:
        return []
    last = content["attempts"][-1]
    quiz = content["quiz"]
    return [_item(unit, "quiz", quiz[i]["question"]) for i in last.get("missed", []) if 0 <= i < len(quiz)]


def _from_lesson(unit, content: dict) -> list:
    """What the unit's classroom lesson left open: homework gaps (from the last submission,
    so ones fixed in a resubmission are gone) and questions left unclear."""
    session = unit_classroom.existing_session(content)
    after = getattr(session, "after", None) if session else None
    if not after:
        return []
    out = []
    submissions = after.get("submissions") or []
    if submissions:
        out += [_item(unit, "homework", gap) for gap in submissions[-1].get("gaps", [])]
    out += [_item(unit, "question", q["question"]) for q in after.get("qa", []) if not q.get("understood")]
    return out


def collect(record, before_unit_id: str | None = None) -> list:
    """Weak spots, most recent unit first. With `before_unit_id`, only units that come
    before that one in the track (what a lesson on it may build on)."""
    track = record.flow.track
    if track is None:
        return []
    found = []
    for course in track.courses:
        for unit in course.units:
            if unit.id == before_unit_id:
                return _newest_first(found)
            content = record.content.get(unit.id)
            if content:
                found += _from_quiz(unit, content) + _from_lesson(unit, content)
    return _newest_first(found)


def _newest_first(found: list) -> list:
    seen, out = set(), []
    for item in reversed(found):
        key = (item["unit_id"], item["text"])
        if key not in seen:
            seen.add(key)
            out.append(item)
    return out[:MAX_ITEMS]
