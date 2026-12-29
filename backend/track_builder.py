"""Builds a Track with a builder agent, then has reviewers check it.

Reviewers are plain callables `(track, ctx) -> list[str]` of issues, so a new
check is one function added to REVIEWERS. Checks that can be decided by code
(time budget, links) are code, not model calls: they are exact, free, and
can't be talked out of an answer. Only coverage needs judgment, so only
coverage is a model.

The loop never hands back a track that still has issues as if it passed:
after MAX_ROUNDS it raises TrackBuildError carrying what was left.
"""

import logging
import json
import urllib.request
from dataclasses import dataclass, field

from agent_calls import MODEL, get_client
from agents import TRACK_BUILDER_SYSTEM_PROMPT, TRACK_COVERAGE_SYSTEM_PROMPT
from domain.curriculum import DEPTHS, Component, ComponentKind, Course, CurriculumError, Source, Track, Unit
from json_utils import extract_json

log = logging.getLogger("track_builder")

MAX_ROUNDS = 3
PARSE_ATTEMPTS = 2
BUILDER_MAX_TOKENS = 16000  # a multi-course track in Hebrew JSON is long
REVIEW_MAX_TOKENS = 1000
TIME_TOLERANCE = 0.15


class TrackBuildError(Exception):
    def __init__(self, message, issues=None):
        super().__init__(message)
        self.issues = issues or []


@dataclass
class BuildContext:
    goal: str
    sub_topics: list
    scope: dict  # needs "total_minutes"; may carry "depth"
    sources: list = field(default_factory=list)  # [{"url", "title"}]
    uploads: list = field(default_factory=list)  # [{"id", "title", "excerpt", "chars"}]
    profile: object = None
    api_key: str | None = None


# ---- parsing -------------------------------------------------------------

def unit_from_dict(u: dict) -> Unit:
    unit = Unit(id=str(u.get("id", "")), title=str(u.get("title", "")),
                goal=str(u.get("goal", "")), depth=u.get("depth", "practical"))
    for comp in u.get("components", []):
        url = str(comp.get("url") or "")
        upload_id = str(comp.get("upload_id") or "")
        source = Source.WEB if url else Source.UPLOAD if upload_id else Source.GENERATED
        unit.components.append(Component(
            kind=ComponentKind(comp.get("kind")), title=str(comp.get("title", "")),
            source=source, url=url, upload_id=upload_id,
            topic=str(comp.get("topic") or ""), minutes=int(comp.get("minutes") or 0)))
    return unit


def course_from_dict(c: dict) -> Course:
    return Course(id=str(c.get("id", "")), title=str(c.get("title", "")),
                  units=[unit_from_dict(u) for u in c.get("units", [])])


def track_from_dict(data: dict) -> Track:
    """Raises CurriculumError / ValueError for anything the model got wrong."""
    if not isinstance(data, dict) or not isinstance(data.get("courses"), list):
        raise ValueError("expected an object with a courses list")
    track = Track(id=str(data.get("id") or "track"), title=str(data.get("title", "")),
                  courses=[course_from_dict(c) for c in data["courses"]], requires=data.get("requires") or {})
    track.validate()
    return track


def track_to_dict(track: Track) -> dict:
    return {
        "id": track.id, "title": track.title, "version": track.version, "requires": track.requires,
        "minutes": track.minutes,
        "courses": [{
            "id": c.id, "title": c.title, "minutes": c.minutes,
            "units": [{
                "id": u.id, "title": u.title, "goal": u.goal, "depth": u.depth, "minutes": u.minutes,
                "components": [{
                    "kind": k.kind.value, "title": k.title, "url": k.url, "upload_id": k.upload_id,
                    "topic": k.topic, "minutes": k.minutes,
                } for k in u.components],
            } for u in c.units],
        } for c in track.courses],
    }


def outline(track: Track, with_ids: bool = False) -> str:
    """What a reviewer or reviser sees. It lists each component's title and the
    topic of each discussion, not just the unit's goal: a sub-topic taught in
    a reading is covered, and a reviewer shown only goals would say it isn't."""
    lines = [f"מסלול: {track.title}"]
    for c in track.courses:
        lines.append(f"קורס {c.id}: {c.title}")
        for u in c.units:
            lines.append(f"  יחידה {u.id}: {u.title} | מטרה: {u.goal} | עומק: {u.depth} | {u.minutes} דקות")
            for k in u.components:
                topic = f" (נושא הדיון: {k.topic})" if k.topic else ""
                link = f" [{k.url}]" if with_ids and k.url else ""
                up = f" [קובץ {k.upload_id}]" if with_ids and k.upload_id else ""
                lines.append(f"    - {k.kind.value}: {k.title}{topic}{link}{up} ({k.minutes} דק׳)")
    return "\n".join(lines)


# ---- builder -------------------------------------------------------------

def _builder_request(ctx: BuildContext, previous: Track | None, issues: list) -> str:
    parts = [
        f"מטרה: {ctx.goal}",
        "תתי-נושאים: " + "; ".join(map(str, ctx.sub_topics)),
        f"תקציב זמן כולל: {ctx.scope.get('total_minutes')} דקות",
        "מקורות שנמצאו (רק מהם מותר קישור):\n" + "\n".join(
            f"- {s.get('title', '')} | {s['url']}" for s in ctx.sources) if ctx.sources
        else "לא נמצאו מקורות חיצוניים — אל תשתמש בקישורים.",
    ]
    if ctx.uploads:
        parts.append("קבצים שהתלמיד העלה:\n" + "\n".join(
            f"- {u['id']} | {u['title']} | {u.get('chars', len(u.get('excerpt', '')))} תווים | תחילת הקטעים: {u.get('excerpt', '')!r}"
            for u in ctx.uploads))
    if ctx.profile is not None:
        parts.append("פרופיל התלמיד:\n" + ctx.profile.describe())
    if previous is not None and issues:
        parts.append("המסלול הקודם:\n" + outline(previous))
        parts.append("הערות מבקרים לתיקון:\n" + "\n".join(f"- {i}" for i in issues))
    return "\n\n".join(parts)


def apply_required_depth(track: Track, ctx: BuildContext) -> None:
    """Every unit is written at the depth the student asked for. The builder was asked to choose
    one per unit and often picked "practical" for an expert track, which the coverage reviewer
    then flagged round after round; and the reading is written from this field, so a wrong
    one meant shallower material than requested."""
    depth = ctx.scope.get("depth")
    if depth in DEPTHS:
        for course in track.courses:
            for unit in course.units:
                unit.depth = depth


def build_track(ctx: BuildContext, previous: Track | None = None, issues: list | None = None) -> Track:
    request = _builder_request(ctx, previous, issues or [])
    last_error = None
    for _ in range(PARSE_ATTEMPTS):
        content = request if last_error is None else (
            request + f"\n\nהפלט הקודם לא היה תקין ({last_error}). החזר JSON תקין לפי המבנה.")
        response = get_client(ctx.api_key).messages.create(
            model=MODEL, max_tokens=BUILDER_MAX_TOKENS, system=TRACK_BUILDER_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": content}])
        raw = "".join(b.text for b in response.content if b.type == "text").strip()
        try:
            track = track_from_dict(extract_json(raw))
            apply_required_depth(track, ctx)
            return track
        except (json.JSONDecodeError, ValueError, TypeError, AttributeError, CurriculumError) as e:
            last_error = e
            log.warning("[build_track] unusable reply (%s), stop_reason=%s", e, response.stop_reason, extra={"raw": raw[:300]})
    raise TrackBuildError(f"הבונה לא החזיר מסלול תקין: {last_error}")


# ---- reviewers -----------------------------------------------------------

def review_timing(track: Track, ctx: BuildContext) -> list:
    budget = ctx.scope.get("total_minutes")
    if not budget:
        return []
    low, high = budget * (1 - TIME_TOLERANCE), budget * (1 + TIME_TOLERANCE)
    if low <= track.minutes <= high:
        return []
    direction = "קצר" if track.minutes < low else "ארוך"
    return [f"המסלול {direction} מדי: {track.minutes} דקות מול תקציב של {budget} "
            f"(טווח מותר {round(low)}-{round(high)})"]


def check_url(url: str, timeout: float = 5.0) -> bool:
    """Whether the link answers. Some sites reject HEAD, so a 405 counts."""
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "classroom-link-check"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status < 400
    except urllib.error.HTTPError as e:
        return e.code == 405
    except Exception:
        return False


def make_link_reviewer(checker=check_url):
    def review_links(track: Track, ctx: BuildContext) -> list:
        allowed = {s["url"] for s in ctx.sources}
        uploads = {u["id"] for u in ctx.uploads}
        issues = []
        for course in track.courses:
            for unit in course.units:
                for comp in unit.components:
                    if comp.url:
                        if comp.url not in allowed:
                            issues.append(f"{unit.title}: הקישור {comp.url} לא ברשימת המקורות שנמצאו")
                        elif not checker(comp.url):
                            issues.append(f"{unit.title}: הקישור {comp.url} לא נגיש")
                    if comp.upload_id and comp.upload_id not in uploads:
                        issues.append(f"{unit.title}: קובץ {comp.upload_id} לא קיים ברשימת ההעלאות")
        return issues
    return review_links


def review_coverage(track: Track, ctx: BuildContext) -> list:
    request = (f"מטרה: {ctx.goal}\nתתי-נושאים נדרשים: " + "; ".join(map(str, ctx.sub_topics))
               + f"\nעומק נדרש: {ctx.scope.get('depth', '')}\n\n{outline(track)}")
    for _ in range(PARSE_ATTEMPTS):
        response = get_client(ctx.api_key).messages.create(
            model=MODEL, max_tokens=REVIEW_MAX_TOKENS, system=TRACK_COVERAGE_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": request}])
        raw = "".join(b.text for b in response.content if b.type == "text").strip()
        try:
            issues = extract_json(raw)["issues"]
            if isinstance(issues, list):
                return [str(i) for i in issues]
        except (json.JSONDecodeError, ValueError, TypeError, KeyError) as e:
            log.warning("[review_coverage] unusable reply (%s), stop_reason=%s", e, response.stop_reason,
                        extra={"raw": raw[:300]})
            continue
        log.warning("[review_coverage] unusable reply ('issues' is not a list)", extra={"raw": raw[:300]})
    # A reviewer that can't answer must not count as "no issues".
    raise TrackBuildError("מבקר הכיסוי לא החזיר תשובה תקינה")


# An opinion, not a rule: when the rounds run out with only this reviewer still unhappy, the student
# is shown the plan with its remarks, to approve or to change, instead of being given nothing.
review_coverage.advisory = True


def default_reviewers():
    return [review_timing, make_link_reviewer(), review_coverage]


# ---- the loop ------------------------------------------------------------

def run_reviewers(reviewers, track, ctx):
    """(hard issues, advisory remarks): a reviewer marked `advisory` gives opinions, not rules."""
    hard, advisory = [], []
    for review in reviewers:
        (advisory if getattr(review, "advisory", False) else hard).extend(review(track, ctx))
    return hard, advisory


def build_reviewed_track(
    ctx: BuildContext, reviewers=None, previous: Track | None = None, issues: list | None = None
) -> Track:
    """`previous` and `issues` start a revision of an existing track (for
    example the student's rejection reason) instead of a fresh build.

    Time, links and files are checked as rules: a track that breaks one is never returned. The
    coverage reviewer's remarks are fed back like the rest, but if they are all that is left after
    the last round the track is returned with them in `track.notes`: a plan with a stated
    reservation can still be approved or changed, and three rounds of model calls ending in nothing
    cannot."""
    reviewers = reviewers if reviewers is not None else default_reviewers()
    track, issues = previous, list(issues or [])
    for round_number in range(MAX_ROUNDS):
        track = build_track(ctx, previous=track, issues=issues)
        hard, advisory = run_reviewers(reviewers, track, ctx)
        issues = hard + advisory
        if not issues:
            return track
        if not hard and round_number == MAX_ROUNDS - 1:
            track.notes = advisory
            return track
    raise TrackBuildError("המסלול עדיין לא עומד בבדיקות אחרי כל הסבבים", issues)
