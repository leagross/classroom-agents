"""Reviews one stage submission against the stage's required output.

The reviewer reads text only; it cannot run code. The prompt says so, and so
does the screen, because "accepted" must not be read as "tested".

The verdict is decided by the missing list, not by the model's label: a
reply that says accepted while listing something missing is treated as
needs_revision. A reply that can't be parsed raises instead of guessing —
rejecting a good submission, or accepting an unread one, because of our own
parsing failure would be wrong either way.
"""

import logging
import json

from agent_calls import MODEL, get_client
from agents import PROJECT_REVIEW_SYSTEM_PROMPT
from json_utils import extract_json
from track_builder import TrackBuildError

log = logging.getLogger("project_review")

REVIEW_MAX_TOKENS = 2000
PARSE_ATTEMPTS = 2
PRIOR_EXCERPT_CHARS = 300


def _request(project: dict, work, index: int, text: str, profile) -> str:
    stage = work.stages[index]
    prior = []
    for i, s in enumerate(work.stages[:index], 1):
        accepted = next((a for a in reversed(s.attempts) if a.verdict == "accepted"), None)
        if accepted:
            prior.append(f"שלב {i} ({s.task}): {accepted.text[:PRIOR_EXCERPT_CHARS]!r}")
    parts = [
        f"פרויקט: {project.get('title', '')} — {project.get('description', '')}",
        f"שלב {index + 1} מתוך {len(work.stages)}\nמשימה: {stage.task}\nתוצר נדרש: {stage.output}",
        "פרופיל התלמיד:\n" + profile.describe(),
    ]
    if prior:
        parts.append("הוגש בשלבים קודמים:\n" + "\n".join(prior))
    if stage.attempts:
        last = stage.attempts[-1]
        parts.append(f"הניסיון הקודם בשלב הזה נדחה. חסר היה: {last.missing}")
    parts.append("ההגשה:\n" + text)
    return "\n\n".join(parts)


def review_submission(project: dict, work, index: int, text: str, profile, api_key=None) -> dict:
    work.check_can_submit(index, text)
    request = _request(project, work, index, text, profile)
    last_error = None
    for _ in range(PARSE_ATTEMPTS):
        content = request if last_error is None else request + f"\n\nהפלט הקודם לא היה JSON תקין ({last_error})."
        response = get_client(api_key).messages.create(
            model=MODEL, max_tokens=REVIEW_MAX_TOKENS, system=PROJECT_REVIEW_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": content}])
        raw = "".join(b.text for b in response.content if b.type == "text").strip()
        try:
            data = extract_json(raw)
            met = [str(x) for x in data["met"]]
            missing = [str(x) for x in data["missing"]]
            feedback = str(data["feedback"]).strip()
            if not feedback:
                raise ValueError("empty feedback")
        except (json.JSONDecodeError, ValueError, TypeError, KeyError) as e:
            last_error = e
            log.warning("[review_submission] unusable reply (%s)", e, extra={"raw": raw[:300]})
            continue
        verdict = "needs_revision" if missing or data.get("verdict") != "accepted" else "accepted"
        return {"verdict": verdict, "met": met, "missing": missing, "feedback": feedback}
    raise TrackBuildError(f"הבודק לא החזיר משוב תקין: {last_error}")
