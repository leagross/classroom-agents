"""Stage 2 as the app runs it: drives a SyllabusFlow through 2.1-2.5 for one
student and keeps the result so it can be approved, rejected and revised.

The flow object is the source of truth for where a track is; this module only
supplies what each step needs (analysis, the build) and stores the result.
In-memory first, with the DB as the copy that survives restarts, like the
other stores.
"""

import logging
import json
import uuid

import db
from agent_calls import MODEL, get_client
from agents import GOAL_ANALYSIS_SYSTEM_PROMPT
from domain.learner import LearnerProfile
from domain.phases.syllabus import SyllabusFlow, SyllabusState
from domain.state_machine import InvalidStateTransitionError
from json_utils import extract_json
from domain.project_work import ProjectWork, ProjectWorkError
from project_builder import build_project, validate_project
from track_editor import edit_track
import unit_classroom
import weak_spots
from upload_slices import outline
from track_advisor import advise
import unit_discussion
from upload_check import NotTextError, require_text  # noqa: F401 — NotTextError is re-exported for the routes
import usage
from usage import Usage
from unit_content import build_unit_content, grade_quiz, public_view
from project_review import review_submission
from track_builder import BuildContext, TrackBuildError, apply_required_depth, build_reviewed_track, track_from_dict, track_to_dict

log = logging.getLogger("track_service")

MAX_SOURCES = 50
MAX_UPLOADS = 10
MAX_UPLOAD_CHARS = 200_000
TRACKS: dict[str, "TrackRecord"] = {}


class TrackRecord:
    def __init__(self, track_id, user_email, flow, profile, uploads=None):
        self.id, self.user_email, self.flow, self.profile = track_id, user_email, flow, profile
        self.uploads = uploads or []  # [{"id", "title", "text"}] — the student's own material
        self.work: ProjectWork | None = None  # the student doing the project
        self.content: dict = {}  # unit_id -> written material and quiz (answers stay server-side)
        self.advice: dict | None = None  # what the advisor proposed for those remarks: {diagnosis, options}
        self.review_notes: list = []  # what the automatic reviewers still said about the drafted plan
        self.last_edit: dict | None = None  # what the latest edit changed, for the screen
        self.catalog_id: str | None = None  # set while this course is shared in the catalog
        self.unshared = False  # the owner took it out of the catalog; don't put it back by itself
        self.from_catalog = False  # a copy of a shared course; not shared again
        self.usage = Usage()  # what building and running this track has cost the student's key

    def upload_refs(self) -> list:
        """What the builder sees of each upload: its size, and where each of its sections starts."""
        return [{"id": u["id"], "title": u["title"], "excerpt": outline(u["text"]), "chars": len(u["text"])}
                for u in self.uploads]

    def to_dict(self) -> dict:
        f = self.flow
        return {
            "id": self.id, "state": f.state.value, "goal": f.goal, "sub_topics": f.sub_topics,
            "prerequisites": f.prerequisites, "scope": f.scope, "sources": f.sources,
            "sources_unavailable": f.sources_unavailable, "approved": f.approved,
            "project": f.project, "feedback": f.feedback, "profile": self.profile,
            "track": track_to_dict(f.track) if f.track else None,
            "uploads": [{"id": u["id"], "title": u["title"], "chars": len(u["text"])} for u in self.uploads],
            "work": self.work.to_dict() if self.work else None,
            "last_edit": self.last_edit,
            "review_notes": self.review_notes,
            "advice": self.advice,
            "progress": progress(self),
            "catalog_id": self.catalog_id,
            "from_catalog": self.from_catalog,
            "unshared": self.unshared,
            "usage": self.usage.summary(),
        }

    def to_storage(self) -> dict:
        """Everything, including the uploaded text, which the API view leaves out."""
        return {**self.to_dict(), "uploads": self.uploads, "content": self.content, "usage_raw": self.usage.to_dict()}

    @classmethod
    def from_dict(cls, d: dict, user_email):
        flow = SyllabusFlow(
            state=SyllabusState(d["state"]), goal=d["goal"], sub_topics=d["sub_topics"],
            prerequisites=d["prerequisites"], scope=d["scope"], sources=d["sources"],
            sources_unavailable=d["sources_unavailable"], approved=d["approved"],
            project=d["project"], feedback=d["feedback"],
            track=track_from_dict(d["track"]) if d.get("track") else None,
        )
        record = cls(d["id"], user_email, flow, d.get("profile"), d.get("uploads"))
        record.work = ProjectWork.from_dict(d["work"]) if d.get("work") else None
        record.last_edit = d.get("last_edit")
        record.review_notes = d.get("review_notes") or []
        record.advice = d.get("advice")
        record.catalog_id = d.get("catalog_id")
        record.from_catalog = bool(d.get("from_catalog"))
        record.unshared = bool(d.get("unshared"))
        record.content = d.get("content") or {}
        record.usage = Usage.from_dict(d.get("usage_raw"))
        return record


PASS_RATIO = 0.75


def _costs_money(fn):
    """Everything the model is asked while `fn` runs is counted on the record
    itself, so `_store` inside `fn` saves it too. The first argument is the record."""

    def wrapper(record, *args, **kwargs):
        token = usage.activate(record.usage)
        try:
            return fn(record, *args, **kwargs)
        finally:
            usage.deactivate(token)

    wrapper.__name__ = fn.__name__
    wrapper.__doc__ = fn.__doc__
    return wrapper


def progress(record: TrackRecord) -> dict:
    """Where the student is. A unit counts as done when it was written and read
    (opened), the quiz was passed at PASS_RATIO or better in some attempt, and
    the student took part in the discussion at least once. Derived from what
    is stored, never kept as a separate flag that could disagree with it."""
    if record.flow.track is None:
        return {"units": {}, "done_units": 0, "total_units": 0, "next_unit": None}
    units, next_unit, done = {}, None, 0
    for course in record.flow.track.courses:
        for unit in course.units:
            c = record.content.get(unit.id)
            best = max((a["score"] / a["total"] for a in c["attempts"]), default=None) if c else None
            talked = bool(c and c.get("discussion") and c["discussion"]["student_messages"] > 0)
            passed = best is not None and best >= PASS_RATIO
            is_done = bool(c) and passed and talked
            # Material that came ready from the catalog is not "opened" until used.
            used = bool(c) and (not c.get("prepared") or bool(c["attempts"] or c.get("discussion") or c.get("classroom")))
            units[unit.id] = {"opened": used, "quiz_best": best, "quiz_passed": passed,
                              "discussed": talked, "done": is_done}
            done += is_done
            if not is_done and next_unit is None:
                next_unit = unit.id
    return {"units": units, "done_units": done, "total_units": len(units), "next_unit": next_unit}


def summary(record: TrackRecord) -> dict:
    p = progress(record)
    t = record.flow.track
    return {"id": record.id, "title": t.title if t else record.flow.goal, "goal": record.flow.goal,
            "state": record.flow.state.value, "approved": record.flow.approved,
            "minutes": t.minutes if t else 0, "done_units": p["done_units"], "total_units": p["total_units"]}


def list_for(user_email: str | None, ids: list) -> list:
    """The student's tracks: everything stored under their account, plus the
    ids this browser remembers (a visitor without an account has only those).
    Ids that don't exist or belong to someone else are skipped."""
    found = {}
    if user_email:
        for row in db.list_tracks_for_user(user_email):
            found[row["id"]] = TrackRecord.from_dict(row["data"], user_email)
        for r in TRACKS.values():
            if r.user_email == user_email:
                found.setdefault(r.id, r)
    for track_id in ids[:50]:
        if track_id not in found:
            try:
                found[track_id] = get(track_id, user_email)
            except KeyError:
                pass
    return [summary(r) for r in found.values() if r.flow.track is not None]


def owned_records(user_email: str, limit: int = 5) -> list:
    """The signed-in student's own tracks, most recently stored first (the ones in this
    process, plus what the database has)."""
    found = {r.id: r for r in TRACKS.values() if r.user_email == user_email}
    for row in db.list_tracks_for_user(user_email, limit=limit):
        found.setdefault(row["id"], TrackRecord.from_dict(row["data"], user_email))
    return [r for r in found.values() if r.flow.track is not None][:limit]


def _store(record: TrackRecord) -> None:
    TRACKS[record.id] = record
    db.save_track(record.id, record.user_email, record.to_storage())


def get(track_id: str, user_email: str | None) -> TrackRecord:
    """KeyError when missing, or when it belongs to someone else — the two are
    deliberately indistinguishable to the caller."""
    record = TRACKS.get(track_id)
    if record is None:
        row = db.load_track(track_id)
        if row:
            record = TrackRecord.from_dict(row["data"], row["user_email"])
            TRACKS[track_id] = record
    if record is None or (record.user_email and record.user_email != user_email):
        raise KeyError(track_id)
    return record


def clean_sources(sources) -> list:
    out = []
    for s in (sources or [])[:MAX_SOURCES]:
        url = s.get("url") if isinstance(s, dict) else None
        if isinstance(url, str) and url.startswith("https://"):
            out.append({"url": url, "title": str(s.get("title", ""))[:200]})
    return out


def analyze_goal(goal: str, profile, api_key: str | None) -> tuple[list, list]:
    for _ in range(2):
        response = get_client(api_key).messages.create(
            model=MODEL, max_tokens=2000, system=GOAL_ANALYSIS_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": f"מטרה: {goal}\n\nפרופיל התלמיד:\n{profile.describe()}"}])
        raw = "".join(b.text for b in response.content if b.type == "text").strip()
        try:
            data = extract_json(raw)
            topics = [str(t) for t in data["sub_topics"] if str(t).strip()]
            if topics:
                return topics, [str(p) for p in data.get("prerequisites", [])]
        except (json.JSONDecodeError, ValueError, TypeError, KeyError, AttributeError):
            pass
        log.warning("[analyze_goal] unusable reply, stop_reason=%s", response.stop_reason, extra={"raw": raw[:400]})
    raise TrackBuildError("לא הצלחתי לפרק את המטרה לתתי-נושאים")


def clean_uploads(uploads) -> list:
    """Assign ids and cap size. Only text goes through. Empty entries are
    ignored; one whose content is not text (a PDF renamed .txt) raises
    NotTextError naming it, because dropping it silently would leave the
    student wondering why their material was not used."""
    out = []
    for u in (uploads or [])[:MAX_UPLOADS]:
        text = u.get("text") if isinstance(u, dict) else None
        if isinstance(text, str) and text.strip():
            title = str(u.get("title") or "קובץ ללא שם").strip()[:200]
            require_text(title, text)
            out.append({"id": uuid.uuid4().hex[:8], "title": title, "text": text[:MAX_UPLOAD_CHARS]})
    return out


def _context(record: TrackRecord, profile, api_key) -> BuildContext:
    f = record.flow
    return BuildContext(goal=f.goal, sub_topics=f.sub_topics, scope=f.scope, sources=f.sources,
                        uploads=record.upload_refs(), profile=profile, api_key=api_key)


def clean_topics(topics) -> list:
    return [t.strip() for t in (topics or []) if isinstance(t, str) and t.strip()][:12]


def draft(goal: str, profile, user_email, sources=None, uploads=None, api_key=None, reviewers=None,
          sub_topics=None, prerequisites=None) -> TrackRecord:
    """2.1 -> 2.5. Raises TrackBuildError if the track can't be made to pass."""
    flow = SyllabusFlow()
    record = TrackRecord(str(uuid.uuid4()), user_email, flow, profile.to_dict(), clean_uploads(uploads))
    token = usage.activate(record.usage)  # a draft that fails is never stored, so its cost is only in the log
    try:
        return _draft_into(record, flow, goal, profile, sources, api_key, reviewers, sub_topics, prerequisites)
    finally:
        usage.deactivate(token)


def _draft_into(record, flow, goal, profile, sources, api_key, reviewers, sub_topics, prerequisites) -> TrackRecord:
    flow.goal = goal.strip()
    flow.sub_topics = clean_topics(sub_topics)
    flow.prerequisites = list(prerequisites or [])
    if not flow.sub_topics:  # the client normally analysed first, to search by sub-topic
        flow.sub_topics, flow.prerequisites = analyze_goal(flow.goal, profile, api_key)  # 2.1
    flow.transition_to(SyllabusState.SCOPING)
    flow.scope = {"total_minutes": profile.time_budget_minutes, "depth": profile.target_depth}  # 2.2
    flow.transition_to(SyllabusState.RESEARCHING_SOURCES)
    flow.sources = clean_sources(sources)  # 2.3: the client brings what it found
    flow.sources_unavailable = not flow.sources
    flow.transition_to(SyllabusState.BUILDING_SYLLABUS)
    flow.track = build_reviewed_track(_context(record, profile, api_key), reviewers)  # 2.4
    record.review_notes = list(flow.track.notes)
    record.advice = advise(_context(record, profile, api_key), flow.track, record.review_notes) if record.review_notes else None
    flow.transition_to(SyllabusState.AWAITING_APPROVAL)  # 2.5
    _store(record)
    return record


def approve(record: TrackRecord) -> TrackRecord:
    record.flow.approve()
    _store(record)
    return record


@_costs_money
def edit(record: TrackRecord, instruction: str, profile, api_key=None, reviewers=None) -> TrackRecord:
    """Change the track the student already has, from their instruction.

    The flow is only touched once the edited track passed everything, so a
    failed edit leaves the record exactly as it was. After a successful one
    the track needs approving again, and the project is kept if it still fits
    the changed track and dropped, with the reason shown, if it no longer does.
    Once work on the project has started, editing is refused: stages already
    submitted are tied to units that an edit could remove."""
    if record.work is not None:
        raise ProjectWorkError("אי אפשר לשנות את המסלול אחרי שהתחלת לעבוד על הפרויקט")
    flow = record.flow
    if flow.state not in (SyllabusState.AWAITING_APPROVAL, SyllabusState.DEFINING_PROJECT,
                          SyllabusState.BUILDING_PRESENTATIONS):
        raise InvalidStateTransitionError(f"SyllabusFlow: the track can't be edited in {flow.state}")
    result = edit_track(_context(record, profile, api_key), flow.track, instruction, reviewers)
    flow.apply_track_edit(result.track, instruction)
    record.review_notes = list(result.track.notes)  # what the coverage reviewer still says, if anything
    record.advice = (advise(_context(record, profile, api_key), flow.track, record.review_notes)
                     if record.review_notes else None)
    record.from_catalog = False  # changed, so it is a course of its own now
    for unit_id in result.touched_ids:
        record.content.pop(unit_id, None)  # written for a unit that no longer reads the same
    project_reset = False
    if flow.project and validate_project(flow.project, flow.track):
        flow.project = {}
        project_reset = True
    record.last_edit = {
        "summary": result.summary, "added": result.added, "removed": result.removed,
        "replaced": result.replaced, "unchanged_units": result.unchanged_units,
        "project_reset": project_reset,
    }
    _store(record)
    return record


@_costs_money
def apply_advice(record: TrackRecord, index: int, api_key=None) -> TrackRecord:
    """Carry out one of the advisor's options: an edit, with the new time budget or depth the option
    carries. If the edit does not go through, the budget and depth go back to what they were."""
    options = (record.advice or {}).get("options") or []
    if not isinstance(index, int) or isinstance(index, bool) or not 0 <= index < len(options):
        raise ValueError("האפשרות הזו כבר לא זמינה")
    option = options[index]
    flow = record.flow
    if option.get("depth") and record.content:
        raise ProjectWorkError("אי אפשר לשנות עומק אחרי שהתחלת ללמוד ביחידות")
    before = (dict(record.profile), dict(flow.scope))
    profile = dict(record.profile)
    if "total_minutes" in option:
        profile["time_budget_minutes"] = option["total_minutes"]
        flow.scope["total_minutes"] = option["total_minutes"]
    if option.get("depth"):
        profile["target_depth"] = option["depth"]
        flow.scope["depth"] = option["depth"]
    record.profile = profile
    try:
        edit(record, option["instruction"], LearnerProfile.from_dict(profile), api_key)
        if option.get("depth"):
            apply_required_depth(flow.track, _context(record, None, api_key))
            _store(record)
    except Exception:
        record.profile, flow.scope = before
        raise
    return record


@_costs_money
def define_project(record: TrackRecord, profile, api_key=None, feedback: str = "") -> TrackRecord:
    """2.6. The first call moves the flow into DEFINING_PROJECT (which needs
    the approved track); later calls revise the project from the student's
    feedback. A failed build leaves the previous project in place."""
    flow = record.flow
    if flow.state is SyllabusState.AWAITING_APPROVAL:
        flow.transition_to(SyllabusState.DEFINING_PROJECT)
    elif flow.state is not SyllabusState.DEFINING_PROJECT:
        raise InvalidStateTransitionError(f"SyllabusFlow: the project cannot be defined in {flow.state}")
    try:
        flow.project = build_project(
            flow.goal, profile, flow.track, api_key,
            previous=flow.project or None, feedback=feedback)
    finally:
        _store(record)
    return record


def approve_project(record: TrackRecord) -> TrackRecord:
    flow = record.flow
    if flow.state is SyllabusState.AWAITING_APPROVAL and flow.approved and flow.project:
        flow.transition_to(SyllabusState.DEFINING_PROJECT)  # the kept project, after a re-approved edit
    flow.transition_to(SyllabusState.BUILDING_PRESENTATIONS)
    _store(record)
    return record


def start_project_work(record: TrackRecord) -> TrackRecord:
    """Begin doing the project. Only an approved project can be worked on,
    and starting twice keeps the progress already made."""
    if record.flow.state is not SyllabusState.BUILDING_PRESENTATIONS:
        raise InvalidStateTransitionError("הפרויקט עוד לא אושר")
    if record.work is None:
        record.work = ProjectWork.from_project(record.flow.project)
        _store(record)
    return record


@_costs_money
def submit_stage(record: TrackRecord, index: int, text: str, profile, api_key=None) -> TrackRecord:
    """Review a submission and record the result. The review runs first and
    state changes only after it succeeded, so a failure loses nothing."""
    if record.work is None:
        raise ProjectWorkError("הפרויקט עוד לא התחיל")
    result = review_submission(record.flow.project, record.work, index, text, profile, api_key)
    record.work.record_review(index, text, result["verdict"], result["feedback"], result["met"], result["missing"])
    _store(record)
    return record


def _unit(record: TrackRecord, unit_id: str):
    if record.flow.track is None or not record.flow.approved and record.flow.state is SyllabusState.AWAITING_APPROVAL:
        raise InvalidStateTransitionError("המסלול עוד לא אושר")
    for course in record.flow.track.courses:
        for unit in course.units:
            if unit.id == unit_id:
                return unit
    raise KeyError(unit_id)


def unit_view(record: TrackRecord, unit_id: str) -> dict:
    unit = _unit(record, unit_id)
    return public_view(unit, record.content.get(unit_id))


@_costs_money
def generate_unit(record: TrackRecord, unit_id: str, api_key=None) -> dict:
    """Write the unit's material once; calling again returns what exists."""
    unit = _unit(record, unit_id)
    if unit_id not in record.content:
        record.content[unit_id] = build_unit_content(unit, record.profile, record.uploads, api_key)
        _store(record)
    return public_view(unit, record.content[unit_id])


def grade_unit_quiz(record: TrackRecord, unit_id: str, answers: list) -> dict:
    _unit(record, unit_id)
    content = record.content.get(unit_id)
    if content is None:
        raise ProjectWorkError("היחידה עוד לא נכתבה")
    result = grade_quiz(content, answers)
    _store(record)
    return result


def _content_for(record: TrackRecord, unit_id: str):
    unit = _unit(record, unit_id)
    content = record.content.get(unit_id)
    if content is None:
        raise ProjectWorkError("היחידה עוד לא נכתבה")
    return unit, content


def has_unit_classroom(record: TrackRecord, unit_id: str) -> bool:
    _, content = _content_for(record, unit_id)
    return unit_classroom.existing_session(content) is not None


@_costs_money
def open_unit_classroom(record: TrackRecord, unit_id: str, user_email=None, api_key=None):
    """The live-classroom session for a unit. Planned once; later calls return
    the same session, so coming back costs nothing and keeps the conversation."""
    unit, content = _content_for(record, unit_id)
    session = unit_classroom.existing_session(content)
    if session is None:
        session = unit_classroom.open_session(unit, content, record.profile, user_email, api_key,
                                              weak=weak_spots.collect(record, before_unit_id=unit_id))
        _store(record)
    return session


@_costs_money
def open_unit_discussion(record: TrackRecord, unit_id: str, api_key=None) -> dict:
    unit, content = _content_for(record, unit_id)
    unit_discussion.open_discussion(unit, content, record.profile, api_key)
    _store(record)
    return public_view(unit, content)


@_costs_money
def post_discussion_message(record: TrackRecord, unit_id: str, text: str, api_key=None) -> dict:
    unit, content = _content_for(record, unit_id)
    result = unit_discussion.post_message(unit, content, record.profile, text, api_key)
    if result["accepted"]:
        _store(record)
    return {**result, "unit": public_view(unit, content)}
