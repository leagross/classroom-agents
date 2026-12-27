"""The shared course catalog: a course one student built can be taken by
others without paying to build it again.

Only what is the same for every student is copied into it: the structure and
the written material (readings, quizzes, project briefs). Discussions, quiz
attempts, the final project, the goal the student typed and their account never
go in, and a course that uses uploaded files can't be published at all.
An approved course is shared by itself (the approval screen says so); the
owner can take it out again, and it then stays out.

Anyone can report a course. REPORTS_TO_HIDE different reporters hide it until
an admin decides; a course an admin removed cannot be shared back.

Removal hides the entry but does not erase it: a compromised or careless
admin account can take every course out of the catalog, but — unlike a
destructive delete — that is undone with one restore call, and every admin
action is logged with who did it. A removed entry stays inert either way:
nothing public ever reads an entry whose status isn't "listed" or "hidden",
and nothing here ever touches a student's own TrackRecord, so removal can
empty the catalog but can never take away what a student already has.
"""

import copy
import hashlib
import logging
import os
import uuid

import db
from domain.phases.syllabus import SyllabusFlow, SyllabusState
from domain.state_machine import InvalidStateTransitionError
from track_builder import track_from_dict, track_to_dict
from track_service import TrackRecord, _store

log = logging.getLogger("catalog")

SHARED_CONTENT = ("readings", "quiz", "quiz_grounded", "briefs")
REPORTS_TO_HIDE = 3
MAX_REPORTS = 50
MAX_NOTE_CHARS = 500
REASONS = {"wrong": "טעות בתוכן", "inappropriate": "תוכן לא הולם", "personal": "מכיל פרטים אישיים", "other": "אחר"}
ENTRIES: dict[str, dict] = {}  # in memory, with the DB as the copy that survives restarts


class NotShareableError(Exception):
    pass


def _units(track):
    return [u for c in track.courses for u in c.units]


def _load(entry_id: str) -> dict | None:
    return ENTRIES.get(entry_id) or db.load_catalog_entry(entry_id)


def _save(entry: dict) -> None:
    ENTRIES[entry["id"]] = entry
    db.save_catalog_entry(entry["id"], entry)


def status(entry_id: str | None) -> str | None:
    """"listed", "hidden" (reported, waiting for an admin), "removed" (by an
    admin), "unlisted" (by its owner), or None when there is no entry."""
    entry = _load(entry_id) if entry_id else None
    return _status(entry) if entry else None


def _status(entry: dict) -> str:
    if entry.get("removed"):
        return "removed"
    if entry.get("unlisted"):
        return "unlisted"
    return "hidden" if len(entry.get("reports", [])) >= REPORTS_TO_HIDE else "listed"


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
    previous = _load(entry_id) or {}
    if previous.get("removed"):
        raise NotShareableError("הקורס הוסר מהקטלוג על ידי מנהל ולא ניתן לשתף אותו שוב")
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
        "reports": previous.get("reports", []),  # an update does not wash them away
    }
    _save(entry)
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
    """Students who already took the course keep their copy. A reported or
    removed entry is kept, out of sight, so sharing again can't reset it."""
    if not record.catalog_id:
        return
    entry = _load(record.catalog_id)
    if entry and (entry.get("reports") or entry.get("removed")):
        _save({**entry, "unlisted": True})
    else:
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


def _all() -> list:
    found = {e["id"]: e for e in db.list_catalog_entries()}
    found.update(ENTRIES)
    return list(found.values())


def entries() -> list:
    return [_summary(e) for e in _all() if _status(e) == "listed"]


def report(entry_id: str, reason: str, note: str, reporter: str) -> None:
    """One report per reporter; reporting again replaces it."""
    if reason not in REASONS:
        raise ValueError("סיבת דיווח לא מוכרת")
    entry = _load(entry_id)
    if entry is None or _status(entry) in ("removed", "unlisted"):
        raise KeyError(entry_id)
    # Only a fingerprint is kept: who reported is nobody's business.
    who = hashlib.sha256((os.environ.get("SESSION_SECRET", "") + reporter).encode()).hexdigest()[:16]
    reports = [r for r in entry.get("reports", []) if r["who"] != who]
    reports.append({"who": who, "reason": reason, "note": note.strip()[:MAX_NOTE_CHARS]})
    _save({**entry, "reports": reports[-MAX_REPORTS:]})
    log.warning("[catalog] course reported", extra={"entry": entry_id, "reason": reason, "reports": len(reports)})


def reported() -> list:
    """What an admin has to look at, with the text needed to judge it."""
    out = []
    for e in _all():
        if e.get("removed") or not e.get("reports"):
            continue
        texts = [r["text"] for c in e["content"].values() for r in c["readings"].values() if r.get("text")]
        out.append({**_summary(e), "status": _status(e), "texts": texts,
                    "reports": [{"reason": REASONS[r["reason"]], "note": r["note"]} for r in e["reports"]]})
    return sorted(out, key=lambda x: len(x["reports"]), reverse=True)


def remove(entry_id: str, by: str) -> None:
    """Take the course out of the catalog and block it from being shared
    again. The content is kept, not erased — nothing public ever reads an
    entry that isn't "listed" or "hidden", so keeping it costs nothing in
    exposure — which is what makes `restore` possible if this was a mistake
    or an abused account rather than a real problem."""
    entry = _load(entry_id)
    if entry is None:
        raise KeyError(entry_id)
    _save({**entry, "removed": True})
    log.warning("[catalog] %s removed course %s (%s)", by, entry_id, entry["track"].get("title"))


def restore(entry_id: str, by: str) -> None:
    """Undo `remove`. Reports are cleared too — this is the admin saying the
    course is fine, the same judgment `dismiss` makes."""
    entry = _load(entry_id)
    if entry is None or not entry.get("removed"):
        raise KeyError(entry_id)
    _save({**entry, "removed": False, "reports": []})
    log.warning("[catalog] %s restored course %s (%s)", by, entry_id, entry["track"].get("title"))


def dismiss(entry_id: str, by: str) -> None:
    """The reports were looked at and the course is fine."""
    entry = _load(entry_id)
    if entry is None:
        raise KeyError(entry_id)
    _save({**entry, "reports": []})
    log.warning("[catalog] %s dismissed reports on course %s (%s)", by, entry_id, entry["track"].get("title"))


def removed_entries() -> list:
    """What an admin sees to undo a removal — kept separate from `reported`
    so a removed course (already handled) doesn't clutter the open queue."""
    return [_summary(e) for e in _all() if e.get("removed")]


def take(entry_id: str, user_email: str | None) -> TrackRecord:
    """A new, already approved copy of the course for this student. No model call."""
    entry = _load(entry_id)
    if entry is None or _status(entry) != "listed":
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
