"""Stage 2.6: one project that grows across the whole track.

The designer proposes it; the checks that can be decided by code are code.
A stage must hang on a real unit, the stages must follow the order of study
(a task can't need what is taught later), and every course contributes, so a
project that ignores half the track is refused rather than shown.
"""

import json

from agent_calls import MODEL, get_client
from agents import PROJECT_SYSTEM_PROMPT
from domain.curriculum import Track
from json_utils import extract_json
from track_builder import TrackBuildError, outline

MAX_ROUNDS = 3
PARSE_ATTEMPTS = 2
PROJECT_MAX_TOKENS = 6000


def validate_project(project, track: Track) -> list:
    """Issues, empty when the project fits the track."""
    if not isinstance(project, dict):
        return ["הפרויקט אינו אובייקט"]
    issues = []
    for field in ("title", "description", "deliverable"):
        if not (isinstance(project.get(field), str) and project[field].strip()):
            issues.append(f"חסר שדה {field}")
    stages = project.get("stages")
    if not isinstance(stages, list) or not stages:
        return issues + ["אין שלבים בפרויקט"]

    position, course_of = {}, {}
    for course in track.courses:
        for unit in course.units:
            position[unit.id] = len(position)
            course_of[unit.id] = course.id
    last, covered = -1, set()
    for i, st in enumerate(stages, 1):
        if not isinstance(st, dict) or not str(st.get("task", "")).strip() or not str(st.get("output", "")).strip():
            issues.append(f"שלב {i}: חסרה משימה או תוצר")
            continue
        uid = st.get("unit_id")
        if uid not in position:
            issues.append(f"שלב {i}: היחידה {uid!r} לא קיימת במסלול")
            continue
        if position[uid] < last:
            issues.append(f"שלב {i}: מוצמד ליחידה שמוקדמת מהשלב הקודם")
        last = max(last, position[uid])
        covered.add(course_of[uid])
    for course in track.courses:
        if course.id not in covered:
            issues.append(f"אין שלב בפרויקט בקורס {course.title}")
    return issues


def _request(goal, profile, track, previous, issues) -> str:
    parts = [f"מטרה: {goal}", "פרופיל התלמיד:\n" + profile.describe(), "המסלול:\n" + outline(track)]
    if previous is not None and issues:
        parts.append("הפרויקט הקודם:\n" + json.dumps(previous, ensure_ascii=False))
        parts.append("הערות לתיקון:\n" + "\n".join(f"- {i}" for i in issues))
    return "\n\n".join(parts)


def _design(goal, profile, track, previous, issues, api_key) -> dict:
    request = _request(goal, profile, track, previous, issues)
    last_error = None
    for _ in range(PARSE_ATTEMPTS):
        content = request if last_error is None else request + f"\n\nהפלט הקודם לא היה JSON תקין ({last_error})."
        response = get_client(api_key).messages.create(
            model=MODEL, max_tokens=PROJECT_MAX_TOKENS, system=PROJECT_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": content}])
        raw = "".join(b.text for b in response.content if b.type == "text").strip()
        try:
            data = extract_json(raw)
            if isinstance(data, dict):
                return data
            last_error = "expected an object"
        except (json.JSONDecodeError, ValueError) as e:
            last_error = e
    raise TrackBuildError(f"מתכנן הפרויקט לא החזיר תשובה תקינה: {last_error}")


def build_project(goal, profile, track, api_key=None, previous=None, feedback="") -> dict:
    """`previous` and `feedback` revise an existing project. Never returns one
    that still fails validation."""
    project = previous
    issues = [feedback] if feedback else []
    for _ in range(MAX_ROUNDS):
        project = _design(goal, profile, track, project, issues, api_key)
        issues = validate_project(project, track)
        if not issues:
            return project
    raise TrackBuildError("הפרויקט עדיין לא מתאים למסלול אחרי כל הסבבים", issues)
