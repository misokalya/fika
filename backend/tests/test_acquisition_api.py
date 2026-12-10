from geoalchemy2.elements import WKTElement

from app.models import PublicationEvent, Route, RouteStop, Stop, User, UserRole, VerificationEvent
from app.services.auth.security import hash_password


def create_user(db_session, username, email, role):
    user = User(
        username=username,
        email=email,
        password_hash=hash_password("TestPassword123!"),
        role=role,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


def token(client, email):
    response = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "TestPassword123!"},
    )
    assert response.status_code == 200
    return response.json()["access_token"]


def auth(token_value):
    return {"Authorization": f"Bearer {token_value}"}


def test_field_researcher_can_submit_and_reviewer_can_verify(
    db_client,
    db_session,
    clean_auth_tables,
):
    collector = create_user(db_session, "collector", "collector@example.com", UserRole.FIELD_RESEARCHER.value)
    reviewer = create_user(db_session, "reviewer", "reviewer@example.com", UserRole.OPERATOR.value)

    submission = db_client.post(
        "/api/v1/acquisition/submissions",
        headers=auth(token(db_client, collector.email)),
        json={
            "entity_type": "stop",
            "payload": {"name": "Observed Stop", "longitude": 36.82, "latitude": -3.38},
            "source_type": "field_gps",
            "source_reference": "survey-2026-12-08-01",
            "notes": "Candidate only",
        },
    )
    assert submission.status_code == 201
    submission_id = submission.json()["id"]
    assert submission.json()["status"] == "pending"

    reviewed = db_client.post(
        f"/api/v1/acquisition/submissions/{submission_id}/review",
        headers=auth(token(db_client, reviewer.email)),
        json={"decision": "verified", "notes": "Geometry and source checked."},
    )
    assert reviewed.status_code == 200
    assert reviewed.json()["status"] == "verified"
    assert db_session.query(VerificationEvent).filter_by(submission_id=submission_id).count() == 1

    corrected = db_client.patch(
        f"/api/v1/acquisition/submissions/{submission_id}",
        headers=auth(token(db_client, reviewer.email)),
        json={"payload": {"name": "Corrected Observed Stop", "longitude": 36.82, "latitude": -3.38}, "notes": "Corrected name."},
    )
    assert corrected.status_code == 200
    assert corrected.json()["status"] == "needs_review"

    reviewed_again = db_client.post(
        f"/api/v1/acquisition/submissions/{submission_id}/review",
        headers=auth(token(db_client, reviewer.email)),
        json={"decision": "verified", "notes": "Correction checked."},
    )
    assert reviewed_again.status_code == 200

    published = db_client.post(
        f"/api/v1/acquisition/submissions/{submission_id}/publish",
        headers=auth(token(db_client, reviewer.email)),
    )
    assert published.status_code == 200
    assert published.json()["published_entity_type"] == "stop"
    assert published.json()["published_entity_id"] is not None
    assert db_session.query(PublicationEvent).filter_by(submission_id=submission_id).count() == 1


def test_unverified_submission_cannot_be_published(db_client, db_session, clean_auth_tables):
    collector = create_user(db_session, "collector2", "collector2@example.com", UserRole.FIELD_RESEARCHER.value)
    reviewer = create_user(db_session, "reviewer2", "reviewer2@example.com", UserRole.OPERATOR.value)
    response = db_client.post(
        "/api/v1/acquisition/submissions",
        headers=auth(token(db_client, collector.email)),
        json={
            "entity_type": "stop",
            "payload": {"name": "Unpublished Stop", "longitude": 36.80, "latitude": -3.40},
            "source_type": "field_gps",
        },
    )
    submission_id = response.json()["id"]
    published = db_client.post(
        f"/api/v1/acquisition/submissions/{submission_id}/publish",
        headers=auth(token(db_client, reviewer.email)),
    )
    assert published.status_code == 409


def test_invalid_verified_stop_payload_returns_422(db_client, db_session, clean_auth_tables):
    collector = create_user(db_session, "collector3", "collector3@example.com", UserRole.FIELD_RESEARCHER.value)
    reviewer = create_user(db_session, "reviewer3", "reviewer3@example.com", UserRole.OPERATOR.value)
    response = db_client.post(
        "/api/v1/acquisition/submissions",
        headers=auth(token(db_client, collector.email)),
        json={"entity_type": "stop", "payload": {"name": "Invalid Stop"}, "source_type": "manual"},
    )
    submission_id = response.json()["id"]
    db_client.post(
        f"/api/v1/acquisition/submissions/{submission_id}/review",
        headers=auth(token(db_client, reviewer.email)),
        json={"decision": "verified"},
    )
    published = db_client.post(
        f"/api/v1/acquisition/submissions/{submission_id}/publish",
        headers=auth(token(db_client, reviewer.email)),
    )
    assert published.status_code == 422


def test_verified_route_publication_validates_and_creates_memberships(
    db_client,
    db_session,
    clean_auth_tables,
):
    collector = create_user(db_session, "collector4", "collector4@example.com", UserRole.FIELD_RESEARCHER.value)
    reviewer = create_user(db_session, "reviewer4", "reviewer4@example.com", UserRole.OPERATOR.value)
    stops = []
    for index, coordinate in enumerate(((36.80, -3.40), (36.81, -3.41)), start=1):
        stop = Stop(
            name=f"Publication Stop {index}",
            stop_type="formal",
            location=WKTElement(f"POINT({coordinate[0]} {coordinate[1]})", srid=4326),
            is_verified=True,
            is_active=True,
        )
        db_session.add(stop)
        stops.append(stop)
    db_session.flush()

    response = db_client.post(
        "/api/v1/acquisition/submissions",
        headers=auth(token(db_client, collector.email)),
        json={
            "entity_type": "route",
            "payload": {
                "code": "ARU-PUBLISHED-TEST",
                "name": "Published Test Route",
                "path": [[36.80, -3.40], [36.81, -3.41]],
                "route_stops": [
                    {"stop_id": stops[0].id, "sequence": 1},
                    {"stop_id": stops[1].id, "sequence": 2},
                ],
            },
            "source_type": "manual",
        },
    )
    submission_id = response.json()["id"]
    db_client.post(
        f"/api/v1/acquisition/submissions/{submission_id}/review",
        headers=auth(token(db_client, reviewer.email)),
        json={"decision": "verified"},
    )
    published = db_client.post(
        f"/api/v1/acquisition/submissions/{submission_id}/publish",
        headers=auth(token(db_client, reviewer.email)),
    )
    assert published.status_code == 200
    route_id = published.json()["published_entity_id"]
    assert db_session.query(Route).filter_by(id=route_id, is_active=True).one()
    assert db_session.query(RouteStop).filter_by(route_id=route_id).count() == 2


def test_collector_can_save_draft_then_submit_for_review(db_client, db_session, clean_auth_tables):
    collector = create_user(db_session, "collector5", "collector5@example.com", UserRole.FIELD_RESEARCHER.value)
    collector_token = token(db_client, collector.email)
    response = db_client.post(
        "/api/v1/acquisition/submissions",
        headers=auth(collector_token),
        json={
            "entity_type": "stop",
            "payload": {"name": "Draft Stop", "longitude": 36.70, "latitude": -3.30},
            "source_type": "manual",
            "status": "draft",
        },
    )
    assert response.status_code == 201
    submission_id = response.json()["id"]
    assert response.json()["status"] == "draft"
    submitted = db_client.post(
        f"/api/v1/acquisition/submissions/{submission_id}/submit",
        headers=auth(collector_token),
    )
    assert submitted.status_code == 200
    assert submitted.json()["status"] == "pending"


def test_passenger_cannot_submit_acquisition(db_client, db_session, clean_auth_tables):
    passenger = create_user(db_session, "passenger", "passenger@example.com", UserRole.PASSENGER.value)
    response = db_client.post(
        "/api/v1/acquisition/submissions",
        headers=auth(token(db_client, passenger.email)),
        json={"entity_type": "stop", "payload": {"name": "Nope"}, "source_type": "user_report"},
    )
    assert response.status_code == 403
