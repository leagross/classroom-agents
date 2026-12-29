"""Changes to a track the student already has: edit, don't rebuild.

The model returns a list of operations (add, remove or replace a unit or a
course) and code applies them. Everything not named stays as it was, which
is guaranteed by construction rather than asked of the model. What changed
is read off the before and after, not taken from the model's own account.

The edit is made on a copy. Only a result that passes structure and the
reviewers replaces the original; if the rounds run out, the original is
untouched.
"""

import logging
import copy
import json
from dataclasses import dataclass

from agent_calls import MODEL, get_client
from agents import TRACK_EDITOR_SYSTEM_PROMPT
from domain.curriculum import CurriculumError, Track
from json_utils import extract_json
import track_builder
from track_builder import BuildContext, TrackBuildError, course_from_dict, outline, track_to_dict, unit_from_dict

log = logging.getLogger("track_editor")

MAX_ROUNDS = 3
EDIT_MAX_TOKENS = 8000
MAX_OPERATIONS = 20


@dataclass
class EditResult:
    track: Track
    summary: str
    added: list  # unit titles
    removed: list
    replaced: list
    unchanged_units: int
    touched_ids: tuple = ()  # units removed or replaced: anything written for them is stale


def _find_unit(track: Track, unit_id):
    for course in track.courses:
        for i, unit in enumerate(course.units):
            if unit.id == unit_id:
                return course, i
    raise CurriculumError(f"אין יחידה עם המזהה {unit_id!r}")


def _find_course(track: Track, course_id):
    for i, course in enumerate(track.courses):
        if course.id == course_id:
            return i
    raise CurriculumError(f"אין קורס עם המזהה {course_id!r}")


def apply_operations(track: Track, operations: list) -> None:
    """Mutates `track`. Raises CurriculumError for any operation that doesn't
    fit; the caller works on a copy, so a half-applied list is discarded."""
    if not isinstance(operations, list) or not operations:
        raise CurriculumError("לא הוחזרו פעולות עריכה")
    if len(operations) > MAX_OPERATIONS:
        raise CurriculumError(f"יותר מדי פעולות ({len(operations)})")
    for op in operations:
        kind = op.get("op") if isinstance(op, dict) else None
        if kind == "remove_unit":
            course, i = _find_unit(track, op.get("unit_id"))
            del course.units[i]
        elif kind == "replace_unit":
            course, i = _find_unit(track, op.get("unit_id"))
            unit = unit_from_dict({**op["unit"], "id": op["unit_id"]})
            course.units[i] = unit
        elif kind == "add_unit":
            course = track.courses[_find_course(track, op.get("course_id"))]
            after = op.get("after_unit_id")
            at = 0
            if after is not None:
                owner, i = _find_unit(track, after)
                if owner is not course:
                    raise CurriculumError(f"היחידה {after!r} אינה בקורס {course.id!r}")
                at = i + 1
            course.units.insert(at, unit_from_dict(op["unit"]))
        elif kind == "remove_course":
            gone = track.courses.pop(_find_course(track, op.get("course_id")))
            track.requires = {
                k: [d for d in v if d != gone.id] for k, v in track.requires.items()
                if k != gone.id and any(d != gone.id for d in v)}
        elif kind == "add_course":
            after = op.get("after_course_id")
            at = 0 if after is None else _find_course(track, after) + 1
            track.courses.insert(at, course_from_dict(op["course"]))
        else:
            raise CurriculumError(f"פעולה לא מוכרת: {kind!r}")


def _unit_map(track: Track) -> dict:
    return {u.id: u for c in track.courses for u in c.units}


def _unit_dicts(t: Track) -> dict:
    return {u["id"]: u for c in track_to_dict(t)["courses"] for u in c["units"]}


def diff(before: Track, after: Track):
    """(added, removed, replaced titles, number of untouched units), read off
    the two tracks."""
    def units(t):
        return {u["id"]: u for c in track_to_dict(t)["courses"] for u in c["units"]}

    b, a = units(before), units(after)
    added = [a[i]["title"] for i in a if i not in b]
    removed = [b[i]["title"] for i in b if i not in a]
    replaced = [a[i]["title"] for i in a if i in b and a[i] != b[i]]
    unchanged = sum(1 for i in a if i in b and a[i] == b[i])
    return added, removed, replaced, unchanged


def _request(ctx: BuildContext, track: Track, instruction: str, issues: list) -> str:
    parts = [
        f"מטרה: {ctx.goal}",
        f"תקציב זמן כולל: {ctx.scope.get('total_minutes')} דקות (כרגע במסלול: {track.minutes})",
        "המסלול הקיים:\n" + outline(track, with_ids=True),
        "מקורות מותרים:\n" + ("\n".join(f"- {s['url']}" for s in ctx.sources) or "אין"),
    ]
    if ctx.uploads:
        parts.append("קבצים שהועלו:\n" + "\n".join(f"- {u['id']} | {u['title']}" for u in ctx.uploads))
    parts.append(f"בקשת התלמיד: {instruction}")
    if issues:
        parts.append("הערות על הניסיון הקודם (תקן אותן בפעולות נוספות):\n" + "\n".join(f"- {i}" for i in issues))
    return "\n\n".join(parts)


def _propose(ctx, track, instruction, issues):
    request = _request(ctx, track, instruction, issues)
    last_error = None
    for _ in range(2):
        content = request if last_error is None else request + f"\n\nהפלט הקודם לא היה תקין ({last_error})."
        response = get_client(ctx.api_key).messages.create(
            model=MODEL, max_tokens=EDIT_MAX_TOKENS, system=TRACK_EDITOR_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": content}])
        raw = "".join(b.text for b in response.content if b.type == "text").strip()
        try:
            data = extract_json(raw)
            return str(data.get("summary", "")).strip(), data["operations"]
        except (json.JSONDecodeError, ValueError, TypeError, KeyError, AttributeError) as e:
            last_error = e
            log.warning("[edit_track] unusable reply (%s), stop_reason=%s", e, response.stop_reason, extra={"raw": raw[:300]})
    raise TrackBuildError(f"העורך לא החזיר פעולות תקינות: {last_error}")


def edit_track(ctx: BuildContext, track: Track, instruction: str, reviewers=None) -> EditResult:
    reviewers = reviewers if reviewers is not None else track_builder.default_reviewers()
    work = copy.deepcopy(track)
    issues, summary = [], ""
    for round_number in range(MAX_ROUNDS):
        summary, operations = _propose(ctx, work, instruction, issues)
        candidate = copy.deepcopy(work)
        try:
            apply_operations(candidate, operations)
            candidate.validate()
        except (CurriculumError, KeyError, TypeError, ValueError, AttributeError) as e:
            issues = [f"הפעולות האחרונות לא הוחלו: {e}"]
            continue  # `work` is unchanged; ask again against the same state
        work = candidate
        hard, advisory = track_builder.run_reviewers(reviewers, work, ctx)
        issues = hard + advisory
        # The same rule as a first build: rules stop an edit, but if only the coverage reviewer's
        # opinion is left after the last round, the edited plan is returned with its remarks.
        if not issues or (not hard and round_number == MAX_ROUNDS - 1):
            work.notes = advisory
            work.version = track.version + 1
            added, removed, replaced, unchanged = diff(track, work)
            before, after = _unit_dicts(track), _unit_dicts(work)
            touched = tuple(i for i in before if after.get(i) != before[i])
            return EditResult(work, summary, added, removed, replaced, unchanged, touched)
    raise TrackBuildError("העדכון עדיין לא עומד בבדיקות אחרי כל הסבבים", issues)
