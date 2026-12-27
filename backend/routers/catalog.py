"""The shared course catalog over HTTP. The rules are in catalog.py."""

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

import catalog
import config
from domain.state_machine import InvalidStateTransitionError
from routers.rate_limit import MODEL_CALL, client_id, limit
from routers.tracks import _track_or_404, _user_email

router = APIRouter()
REPORT_CALL = limit("report", 5)
# Scoped per signed-in admin account (client_id uses "u:<email>" once signed
# in), so one compromised account can only act this fast — slow enough that
# a mass-removal script doesn't empty the catalog before anyone notices.
ADMIN_CALL = limit("admin", 20)


class Report(BaseModel):
    reason: str
    note: str = ""


def _is_admin(request: Request) -> bool:
    email = _user_email(request)
    return bool(email) and email.lower() in config.admin_emails()


def _require_admin(request: Request) -> None:
    if not _is_admin(request):
        raise HTTPException(status_code=403, detail="העמוד הזה למנהלים בלבד")


def _on_entry(action, *args):
    try:
        action(*args)
    except KeyError:
        raise HTTPException(status_code=404, detail="הקורס כבר לא בקטלוג")
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return {"ok": True}


@router.post("/api/catalog/{entry_id}/report", dependencies=[REPORT_CALL])
def report_course(entry_id: str, req: Report, request: Request):
    return _on_entry(catalog.report, entry_id, req.reason, req.note, client_id(request))


@router.get("/api/admin/catalog")
def reported_courses(request: Request):
    _require_admin(request)
    return {"courses": catalog.reported(), "removed": catalog.removed_entries()}


@router.post("/api/admin/catalog/{entry_id}/remove", dependencies=[ADMIN_CALL])
def remove_course(entry_id: str, request: Request):
    _require_admin(request)
    return _on_entry(catalog.remove, entry_id, _user_email(request))


@router.post("/api/admin/catalog/{entry_id}/restore", dependencies=[ADMIN_CALL])
def restore_course(entry_id: str, request: Request):
    _require_admin(request)
    return _on_entry(catalog.restore, entry_id, _user_email(request))


@router.post("/api/admin/catalog/{entry_id}/dismiss", dependencies=[ADMIN_CALL])
def dismiss_reports(entry_id: str, request: Request):
    _require_admin(request)
    return _on_entry(catalog.dismiss, entry_id, _user_email(request))


@router.get("/api/catalog")
def list_catalog(request: Request):
    return {"courses": catalog.entries(), "admin": _is_admin(request)}


@router.post("/api/catalog/{entry_id}/take", dependencies=[MODEL_CALL])  # limited, though it costs no model call
def take_course(entry_id: str, request: Request):
    try:
        return {"track_id": catalog.take(entry_id, _user_email(request)).id}
    except KeyError:
        raise HTTPException(status_code=404, detail="הקורס כבר לא בקטלוג")


def _view(record):
    return {**record.to_dict(), "catalog_status": catalog.status(record.catalog_id)}


@router.post("/api/track/{track_id}/publish", dependencies=[MODEL_CALL])
def publish_track(track_id: str, request: Request):
    record = _track_or_404(track_id, request)
    try:
        catalog.publish(record)
    except (InvalidStateTransitionError, catalog.NotShareableError) as e:
        raise HTTPException(status_code=409, detail=str(e))
    return _view(record)


@router.post("/api/track/{track_id}/unpublish")
def unpublish_track(track_id: str, request: Request):
    record = _track_or_404(track_id, request)
    catalog.unpublish(record)
    return _view(record)
