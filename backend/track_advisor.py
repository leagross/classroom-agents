"""When the reviewers still have a remark after every round, ask what the student wants.

A second model reads the remark, the plan and what the student asked for, says in a sentence what is
really going on, and offers a few different ways forward. Each one is an instruction for the existing
editor, optionally with a new time budget or a lower depth; the student picks one (or approves the
plan as it is, or writes something else). Nothing here changes a plan: it only proposes.

It is a convenience: if it fails, the student still has the remarks and the free-text change box.
"""

import json
import logging

from agent_calls import MODEL, get_client
from agents import TRACK_ADVISOR_SYSTEM_PROMPT
from domain.curriculum import DEPTHS
from json_utils import extract_json
from track_builder import BuildContext, outline

log = logging.getLogger("track_advisor")

MAX_OPTIONS = 4
ADVISOR_MAX_TOKENS = 1500
MIN_TOTAL_MINUTES, MAX_TOTAL_MINUTES = 30, 6000  # the range a track budget may take
LIMITS = {"label": 80, "effect": 300, "instruction": 800}


def _text(value, field):
    return value.strip()[:LIMITS[field]] if isinstance(value, str) and value.strip() else None


def clean_option(raw) -> dict | None:
    """One option as the screen and the editor may use it, or None if it cannot be used."""
    if not isinstance(raw, dict):
        return None
    option = {f: _text(raw.get(f), f) for f in LIMITS}
    if not all(option.values()):
        return None
    minutes = raw.get("total_minutes")
    if minutes is not None:
        if isinstance(minutes, bool) or not isinstance(minutes, int) or not MIN_TOTAL_MINUTES <= minutes <= MAX_TOTAL_MINUTES:
            return None  # a budget we cannot trust is no option at all
        option["total_minutes"] = minutes
    depth = raw.get("depth")
    if depth is not None:
        if depth not in DEPTHS:
            return None
        option["depth"] = depth
    return option


def advise(ctx: BuildContext, track, notes: list) -> dict | None:
    """{"diagnosis", "options": [...]} or None. Never raises: this only helps."""
    request = (
        f"מטרה: {ctx.goal}\nתקציב הזמן שהתלמיד ביקש: {ctx.scope.get('total_minutes')} דקות\n"
        f"העומק שהתלמיד ביקש: {ctx.scope.get('depth', '')}\nהמסלול כרגע: {track.minutes} דקות\n\n"
        f"{outline(track, with_ids=True)}\n\nהערות הבודק:\n" + "\n".join(f"- {n}" for n in notes))
    try:
        for _ in range(2):
            response = get_client(ctx.api_key).messages.create(
                model=MODEL, max_tokens=ADVISOR_MAX_TOKENS, system=TRACK_ADVISOR_SYSTEM_PROMPT,
                messages=[{"role": "user", "content": request}])
            raw = "".join(b.text for b in response.content if b.type == "text").strip()
            try:
                data = extract_json(raw)
                diagnosis = _text(data["diagnosis"], "effect")
                options = [o for o in map(clean_option, data["options"]) if o][:MAX_OPTIONS]
                if diagnosis and options:
                    return {"diagnosis": diagnosis, "options": options}
            except (json.JSONDecodeError, ValueError, TypeError, KeyError, AttributeError):
                pass
            log.warning("[advise] unusable reply, stop_reason=%s", response.stop_reason, extra={"raw": raw[:300]})
    except Exception:  # noqa: BLE001 — a missing key, an overloaded service: the student can still act without advice
        log.exception("[advise] could not ask")
    return None
