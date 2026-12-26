"""The shared course catalog: a course one student built can be taken by
others without paying to build it again.

Only what is the same for every student is copied into it: the structure and
the written material (readings, quizzes, project briefs). Discussions, quiz
attempts, the final project, the goal the student typed and their account never
go in, and a course that uses uploaded files can't be published at all.
An approved course is shared by itself (the approval screen says so); the
owner can take it out again, and it then stays out.
"""

import copy
import logging
import uuid

import db
from domain.phases.syllabus import SyllabusFlow, SyllabusState
from domain.state_machine import InvalidStateTransitionError
from track_builder import track_from_dict, track_to_dict
from track_service import TrackRecord, _store

log = logging.getLogger("catalog")

SHARED_CONTENT = ("readings", "quiz", "quiz_grounded", "briefs")
ENTRIES: dict[str, dict] = {}  # in memory, with the DB as the copy that survives restarts


class NotShareableError(Exception):
    pass


def _units(track):
    return [u for c in track.courses for u in c.units]


def publish(record: TrackRecord) -> str:
    """Add the course to the catalog, or refresh it with the units written since."""
    flow = record.flow
    if flow.track is None or not flow.approved:
        raise InvalidStateTransitionError("אפשר לשתף רק מסלול מאושר")
    if record.from_catalog:
        raise NotShareableError("הקורס הזה נלקח מהקטלוג וכבר נמצא בו")
    if record.uploads:
        raise NotShareableError("מסלול שנבנה עם קבצים שהעלית לא ניתן לשיתוף, כדי שהחומר שלך יישאר פרטי")
    entry_id = record.catalog_id or str(uuid.uuid4())  # never the track's id: that one opens the track
    content = {unit_id: copy.deepcopy({k: c[k] for k in SHARED_CONTENT})
               for unit_id, c in record.content.items()}
    entry = {
        "id": entry_id,
        "track": track_to_dict(flow.track),
        "content": content,
        "level": record.profile["starting_level"],
        "depth": record.profile["target_depth"],
        "time_budget_minutes": record.profile["time_budget_minutes"],
        "sub_topics": flow.sub_topics, "prerequisites": flow.prerequisites,
        "scope": flow.scope, "sources": flow.sources,
    }
    ENTRIES[entry_id] = entry
    db.save_catalog_entry(entry_id, entry)
    record.catalog_id = entry_id
    record.unshared = False
    _store(record)
    return entry_id


def auto_share(record: TrackRecord, *, refresh_only: bool = False) -> None:
    """Share an approved course, or refresh its entry with newly written units.
    Courses that may not or should not be shared are left alone, and a failure
    here never fails what the student was doing."""
    if record.unshared or record.uploads or record.from_catalog:
        return
    if refresh_only and not record.catalog_id:
        return  # approved before sharing was automatic: nothing is shared behind their back
    try:
        publish(record)
    except Exception:  # noqa: BLE001
        log.exception("[catalog] could not share an approved course")


def unpublish(record: TrackRecord) -> None:
    """Students who already took the course keep their copy."""
    if record.catalog_id:
        ENTRIES.pop(record.catalog_id, None)
        db.delete_catalog_entry(record.catalog_id)
        record.catalog_id = None
        record.unshared = True
        _store(record)


def _summary(entry: dict) -> dict:
    track = track_from_dict(entry["track"])
    units = _units(track)
    return {
        "id": entry["id"], "title": track.title, "level": entry["level"], "depth": entry["depth"],
        "minutes": track.minutes, "units": len(units),
        "written_units": sum(u.id in entry["content"] for u in units),
        "courses": [{"title": c.title, "units": [u.title for u in c.units]} for c in track.courses],
    }


def entries() -> list:
    found = {e["id"]: e for e in db.list_catalog_entries()}
    found.update(ENTRIES)
    return [_summary(e) for e in found.values()]


def take(entry_id: str, user_email: str | None) -> TrackRecord:
    """A new, already approved copy of the course for this student. No model call."""
    entry = ENTRIES.get(entry_id) or db.load_catalog_entry(entry_id)
    if entry is None:
        raise KeyError(entry_id)
    entry = copy.deepcopy(entry)
    track = track_from_dict(entry["track"])
    flow = SyllabusFlow(
        state=SyllabusState.AWAITING_APPROVAL, approved=True, goal=track.title, track=track,
        sub_topics=entry["sub_topics"], prerequisites=entry["prerequisites"], scope=entry["scope"],
        sources=entry["sources"], sources_unavailable=not entry["sources"],
    )
    profile = {"topic": track.title, "time_budget_minutes": entry["time_budget_minutes"],
               "target_depth": entry["depth"], "starting_level": entry["level"],
               "goal": "", "level_source": "stated"}
    record = TrackRecord(str(uuid.uuid4()), user_email, flow, profile)
    # "prepared": the material exists but this student has not opened it yet.
    record.content = {k: {**v, "attempts": [], "prepared": True} for k, v in entry["content"].items()}
    record.from_catalog = True
    _store(record)
    return record
