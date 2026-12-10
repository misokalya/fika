from datetime import datetime, timezone
import math
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select, desc
from sqlalchemy.orm import Session
from geoalchemy2.elements import WKTElement
from geoalchemy2.shape import to_shape
from pydantic import ValidationError

from app.dependencies import get_db
from app.models import AcquisitionSubmission, AuditLog, PublicationEvent, Route, RouteStop, Stop, Transfer, UserRole, VerificationEvent
from app.schemas import (
    AcquisitionReview,
    AcquisitionCorrection,
    AcquisitionSubmissionCreate,
    AcquisitionSubmissionResponse,
    RouteCreate,
    StopCreate,
    TransferCreate,
)
from app.services.auth.dependencies import require_roles


router = APIRouter(prefix="/api/v1/acquisition", tags=["Data Acquisition"])
collectors = require_roles(UserRole.FIELD_RESEARCHER, UserRole.OPERATOR, UserRole.ADMIN)
reviewers = require_roles(UserRole.OPERATOR, UserRole.ADMIN)


@router.post("/submissions", response_model=AcquisitionSubmissionResponse, status_code=status.HTTP_201_CREATED)
def create_submission(
    submission_data: AcquisitionSubmissionCreate,
    db: Session = Depends(get_db),
    current_user=Depends(collectors),
):
    submission = AcquisitionSubmission(
        **submission_data.model_dump(exclude={"status"}),
        collector_id=current_user.id,
        status=submission_data.status,
    )
    db.add(submission)
    db.flush()
    db.add(AuditLog(
        actor=current_user.username,
        action="create_acquisition_submission",
        entity_type=submission.entity_type,
        entity_id=submission.id,
        details={"source_type": submission.source_type, "status": submission.status},
    ))
    db.commit()
    db.refresh(submission)
    return submission


@router.post("/submissions/{submission_id}/submit", response_model=AcquisitionSubmissionResponse)
def submit_draft(
    submission_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(collectors),
):
    submission = db.get(AcquisitionSubmission, submission_id)
    if submission is None:
        raise HTTPException(status_code=404, detail="Acquisition submission not found.")
    if submission.collector_id != current_user.id and current_user.role not in {UserRole.OPERATOR.value, UserRole.ADMIN.value}:
        raise HTTPException(status_code=403, detail="Only the collector or an authorized reviewer can submit this draft.")
    if submission.status != "draft":
        raise HTTPException(status_code=409, detail="Only draft submissions can be submitted.")
    submission.status = "pending"
    db.add(AuditLog(actor=current_user.username, action="submit_acquisition_draft", entity_type=submission.entity_type, entity_id=submission.id, details={"status": submission.status}))
    db.commit()
    db.refresh(submission)
    return submission


@router.get("/submissions", response_model=list[AcquisitionSubmissionResponse])
def list_submissions(
    db: Annotated[Session, Depends(get_db)],
    current_user=Depends(reviewers),
    submission_status: Annotated[str | None, Query(alias="status")] = None,
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
):
    query = select(AcquisitionSubmission)
    if submission_status:
        query = query.where(AcquisitionSubmission.status == submission_status)
    return db.scalars(query.order_by(desc(AcquisitionSubmission.created_at)).offset(skip).limit(limit)).all()


@router.post("/submissions/{submission_id}/review", response_model=AcquisitionSubmissionResponse)
def review_submission(
    submission_id: int,
    review: AcquisitionReview,
    db: Session = Depends(get_db),
    current_user=Depends(reviewers),
):
    submission = db.get(AcquisitionSubmission, submission_id)
    if submission is None:
        raise HTTPException(status_code=404, detail="Acquisition submission not found.")
    if submission.status in {"rejected", "superseded"}:
        raise HTTPException(status_code=409, detail="This submission is already closed.")
    now = datetime.now(timezone.utc)
    submission.status = review.decision
    submission.reviewed_by = current_user.id
    submission.reviewed_at = now
    submission.review_notes = review.notes
    db.add(VerificationEvent(
        submission_id=submission.id,
        reviewer_id=current_user.id,
        decision=review.decision,
        notes=review.notes,
    ))
    db.add(AuditLog(
        actor=current_user.username,
        action="review_acquisition_submission",
        entity_type=submission.entity_type,
        entity_id=submission.id,
        details={"decision": review.decision},
    ))
    db.commit()
    db.refresh(submission)
    return submission


@router.patch("/submissions/{submission_id}", response_model=AcquisitionSubmissionResponse)
def correct_submission(
    submission_id: int,
    correction: AcquisitionCorrection,
    db: Session = Depends(get_db),
    current_user=Depends(reviewers),
):
    submission = db.get(AcquisitionSubmission, submission_id)
    if submission is None:
        raise HTTPException(status_code=404, detail="Acquisition submission not found.")
    if submission.published_entity_id is not None or submission.status == "rejected":
        raise HTTPException(status_code=409, detail="This submission can no longer be corrected.")
    submission.payload = correction.payload
    submission.status = "needs_review"
    submission.review_notes = correction.notes
    submission.reviewed_by = current_user.id
    submission.reviewed_at = datetime.now(timezone.utc)
    db.add(AuditLog(actor=current_user.username, action="correct_acquisition_submission", entity_type=submission.entity_type, entity_id=submission.id, details={"status": submission.status}))
    db.commit()
    db.refresh(submission)
    return submission


def _payload_without_capture_metadata(payload: dict) -> dict:
    return {key: value for key, value in payload.items() if key not in {"gps_trace", "gps_accuracy_m"}}


def _publish_stop(db: Session, payload: dict) -> Stop:
    try:
        data = StopCreate.model_validate(_payload_without_capture_metadata(payload))
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors()) from exc
    for existing in db.scalars(select(Stop).where(Stop.is_active.is_(True))).all():
        if existing.name.strip().casefold() == data.name.strip().casefold():
            raise HTTPException(status_code=409, detail="A stop with this name already exists.")
        shape = to_shape(existing.location)
        longitude_delta = (shape.x - data.longitude) * math.cos(math.radians(data.latitude))
        latitude_delta = shape.y - data.latitude
        if math.hypot(longitude_delta, latitude_delta) * 111_320 < 20:
            raise HTTPException(status_code=409, detail="A mapped stop already exists within 20 metres of this location.")
    stop = Stop(
        name=data.name,
        description=data.description,
        stop_type=data.stop_type,
        location=WKTElement(f"POINT({data.longitude} {data.latitude})", srid=4326),
        is_verified=True,
        is_active=True,
    )
    db.add(stop)
    db.flush()
    return stop


def _publish_route(db: Session, payload: dict) -> Route:
    raw = _payload_without_capture_metadata(payload)
    memberships = raw.pop("route_stops", None)
    if not isinstance(memberships, list) or len(memberships) < 2:
        raise HTTPException(status_code=422, detail="A published route requires at least two route_stops entries.")
    try:
        data = RouteCreate.model_validate(raw)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors()) from exc
    if db.scalar(select(Route).where(Route.code == data.code)) is not None:
        raise HTTPException(status_code=409, detail="A route with this code already exists.")
    sequences = [item.get("sequence") for item in memberships if isinstance(item, dict)]
    if len(sequences) != len(set(sequences)) or sorted(sequences) != list(range(1, len(sequences) + 1)):
        raise HTTPException(status_code=422, detail="Route-stop sequences must be unique and contiguous from 1.")
    if data.path is None:
        raise HTTPException(status_code=422, detail="A published route requires route geometry.")
    route = Route(code=data.code, name=data.name, description=data.description, is_active=True)
    coordinates = ", ".join(f"{longitude} {latitude}" for longitude, latitude in data.path)
    route.path = WKTElement(f"LINESTRING({coordinates})", srid=4326)
    db.add(route)
    db.flush()
    for item in memberships:
        stop = db.get(Stop, item.get("stop_id"))
        if stop is None or not stop.is_active or not stop.is_verified:
            raise HTTPException(status_code=422, detail="Published route memberships must reference active verified stops.")
        db.add(RouteStop(route_id=route.id, stop_id=stop.id, sequence=item["sequence"], destination_board=item.get("destination_board")))
    return route


def _publish_transfer(db: Session, payload: dict) -> Transfer:
    try:
        data = TransferCreate.model_validate(_payload_without_capture_metadata(payload))
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors()) from exc
    for route_id in (data.from_route_id, data.to_route_id):
        route = db.get(Route, route_id)
        if route is None or not route.is_active:
            raise HTTPException(status_code=422, detail="Published transfers must reference active routes.")
    for route_id, stop_id in ((data.from_route_id, data.from_stop_id), (data.to_route_id, data.to_stop_id)):
        stop = db.get(Stop, stop_id)
        membership = db.scalar(select(RouteStop).where(RouteStop.route_id == route_id, RouteStop.stop_id == stop_id))
        if stop is None or not stop.is_active or not stop.is_verified or membership is None:
            raise HTTPException(status_code=422, detail="Transfer endpoints must be active verified route stops.")
    transfer = Transfer(**data.model_dump(), is_verified=True)
    db.add(transfer)
    db.flush()
    return transfer


@router.post("/submissions/{submission_id}/publish", response_model=AcquisitionSubmissionResponse)
def publish_submission(
    submission_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(reviewers),
):
    submission = db.get(AcquisitionSubmission, submission_id)
    if submission is None:
        raise HTTPException(status_code=404, detail="Acquisition submission not found.")
    if submission.status != "verified":
        raise HTTPException(status_code=409, detail="Only verified submissions can be published.")
    if submission.published_entity_id is not None:
        raise HTTPException(status_code=409, detail="This submission has already been published.")
    if submission.entity_type == "stop":
        entity = _publish_stop(db, submission.payload)
    elif submission.entity_type == "route":
        entity = _publish_route(db, submission.payload)
    else:
        entity = _publish_transfer(db, submission.payload)
    now = datetime.now(timezone.utc)
    submission.published_by = current_user.id
    submission.published_at = now
    submission.published_entity_id = entity.id
    submission.published_entity_type = submission.entity_type
    db.add(PublicationEvent(submission_id=submission.id, publisher_id=current_user.id, entity_type=submission.entity_type, entity_id=entity.id))
    db.add(AuditLog(actor=current_user.username, action="publish_acquisition_submission", entity_type=submission.entity_type, entity_id=entity.id, details={"submission_id": submission.id}))
    db.commit()
    db.refresh(submission)
    return submission
