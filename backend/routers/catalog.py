"""The shared course catalog over HTTP. The rules are in catalog.py."""

from fastapi import APIRouter, HTTPException, Request

import catalog
from domain.state_machine import InvalidStateTransitionError
from routers.rate_limit import MODEL_CALL
from routers.tracks import _track_or_404, _user_email

router = APIRouter()


@router.get("/api/catalog")
def list_catalog():
    return {"courses": catalog.entries()}


@router.post("/api/catalog/{entry_id}/take", dependencies=[MODEL_CALL])  # limited, though it costs no model call
def take_course(entry_id: str, request: Request):
    try:
        return {"track_id": catalog.take(entry_id, _user_email(request)).id}
    except KeyError:
        raise HTTPException(status_code=404, detail="הקורס כבר לא בקטלוג")


@router.post("/api/track/{track_id}/publish", dependencies=[MODEL_CALL])
def publish_track(track_id: str, request: Request):
    record = _track_or_404(track_id, request)
    try:
        catalog.publish(record)
    except (InvalidStateTransitionError, catalog.NotShareableError) as e:
        raise HTTPException(status_code=409, detail=str(e))
    return record.to_dict()


@router.post("/api/track/{track_id}/unpublish")
def unpublish_track(track_id: str, request: Request):
    record = _track_or_404(track_id, request)
    catalog.unpublish(record)
    return record.to_dict()
