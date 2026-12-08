
import networkx as nx
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.schemas import JourneyObservationCreate
from app.main import app
from app.dependencies import get_db
from app.routers import journeys


class FakeStop:
    def __init__(self, stop_id, is_active=True):
        self.id = stop_id
        self.is_active = is_active


class FakeDB:
    def __init__(self, stops=None):
        self.stops = stops or {}

    def get(self, model, stop_id):
        return self.stops.get(stop_id)


@pytest.fixture
def fake_db():
    return FakeDB({
        1: FakeStop(1),
        2: FakeStop(2),
        3: FakeStop(3, is_active=False),
        4: FakeStop(4),
    })


@pytest.fixture
def client(fake_db):
    def override_get_db():
        yield fake_db

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


@pytest.fixture
def fake_graph():
    graph = nx.MultiDiGraph()
    graph.graph["stop_route_states"] = {
        1: {(1, 10)},
        2: {(2, 10)},
    }
    graph.add_node((1, 10))
    graph.add_node((2, 10))
    return graph


@pytest.fixture
def fake_path_result():
    return {
        "origin_stop_id": 1,
        "destination_stop_id": 2,
        "stops": [1, 2],
        "connections": [],
        "total_connections": 1,
        "ride_connections": 1,
        "transfer_connections": 0,
    }


@pytest.fixture
def fake_instructions():
    return {
        "origin_stop_id": 1,
        "destination_stop_id": 2,
        "steps": [],
        "total_steps": 1,
        "ride_steps": 1,
        "transfer_steps": 0,
    }


def make_route_aware_graph(*, include_walking_transfer=False):
    graph = nx.MultiDiGraph()
    graph.graph["stop_route_states"] = {
        1: {(1, 10), (1, 11)},
        2: {(2, 10), (2, 20)},
        3: {(3, 20)},
        4: {(4, 20)},
    }
    graph.graph["stop_metadata"] = {
        stop_id: {"id": stop_id, "name": f"Stop {stop_id}"}
        for stop_id in (1, 2, 3, 4)
    }

    for stop_id, states in graph.graph["stop_route_states"].items():
        for state in states:
            graph.add_node(
                state,
                name=f"Stop {stop_id}",
                route_id=state[1],
                route_code=f"R-{state[1]}",
                route_name=f"Route {state[1]}",
            )

    graph.add_edge(
        (1, 10), (2, 10), kind="ride", weight=1,
        route_id=10, route_code="R-10", route_name="Route 10",
        destination_board="Stop 3",
    )
    graph.add_edge(
        (2, 10), (2, 20), kind="transfer", transfer_kind="same_stop",
        weight=5, transfer_id=None, from_route_id=10, to_route_id=20,
        from_stop_id=2, to_stop_id=2, from_route_code="R-10",
        to_route_code="R-20", walking_distance_m=0.0,
        distance_provenance="recorded", is_verified=True, notes=None,
    )

    if include_walking_transfer:
        graph.add_edge(
            (2, 10), (3, 20), kind="transfer", transfer_kind="walking",
            weight=5, transfer_id=99, from_route_id=10, to_route_id=20,
            from_stop_id=2, to_stop_id=3, walking_distance_m=125.0,
            distance_provenance="recorded", is_verified=True,
            notes="Use the crossing.",
        )

    graph.add_edge(
        (2, 20), (3, 20), kind="ride", weight=1,
        route_id=20, route_code="R-20", route_name="Route 20",
        destination_board="Stop 3",
    )
    graph.add_edge(
        (3, 20), (4, 20), kind="ride", weight=1,
        route_id=20, route_code="R-20", route_name="Route 20",
        destination_board="Stop 4",
    )
    return graph


def test_route_aware_stop_ids_plan_same_stop_transfer(
    client, monkeypatch
):
    graph = make_route_aware_graph()
    monkeypatch.setattr(
        journeys,
        "build_transit_graph",
        lambda db, verified_transfers_only=True: graph,
    )

    response = client.post(
        "/api/v1/journeys/plan",
        json={"origin_stop_id": 1, "destination_stop_id": 4},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["path"]["stops"] == [1, 2, 2, 3, 4]
    assert data["path"]["transfer_connections"] == 1
    assert data["instructions"]["transfer_steps"] == 1
    assert data["instructions"]["steps"][1]["transfer_kind"] == "same_stop"


def test_route_aware_stop_ids_plan_explicit_walking_transfer(
    client, monkeypatch
):
    graph = make_route_aware_graph(include_walking_transfer=True)
    # Remove the same-stop route change so the explicit transfer is selected.
    graph.remove_edge((2, 10), (2, 20))
    monkeypatch.setattr(
        journeys,
        "build_transit_graph",
        lambda db, verified_transfers_only=True: graph,
    )

    response = client.post(
        "/api/v1/journeys/plan",
        json={"origin_stop_id": 1, "destination_stop_id": 4},
    )

    assert response.status_code == 200
    data = response.json()
    transfer = data["path"]["connections"][1]
    assert transfer["transfer_id"] == 99
    assert transfer["walking_distance_m"] == 125.0
    assert data["instructions"]["steps"][1]["walking_distance_m"] == 125.0


def test_route_aware_stop_with_multiple_memberships_is_resolved(
    client, monkeypatch
):
    graph = make_route_aware_graph()
    monkeypatch.setattr(
        journeys,
        "build_transit_graph",
        lambda db, verified_transfers_only=True: graph,
    )

    response = client.post(
        "/api/v1/journeys/plan",
        json={"origin_stop_id": 1, "destination_stop_id": 4},
    )

    assert response.status_code == 200
    assert response.json()["path"]["connections"][0]["from_stop_id"] == 1
    assert response.json()["path"]["connections"][0]["from_route_id"] == 10


def test_stop_based_journey_success(
    client,
    monkeypatch,
    fake_graph,
    fake_path_result,
    fake_instructions,
):
    monkeypatch.setattr(
        journeys,
        "build_transit_graph",
        lambda db, verified_transfers_only=True: fake_graph,
    )

    monkeypatch.setattr(
        journeys,
        "find_transit_path",
        lambda graph, origin, destination: fake_path_result,
    )

    monkeypatch.setattr(
        journeys,
        "generate_journey_instructions",
        lambda graph, path: fake_instructions,
    )

    response = client.post(
        "/api/v1/journeys/plan",
        json={
            "origin_stop_id": 1,
            "destination_stop_id": 2,
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["status"] == "success"
    assert data["origin_stop_id"] == 1
    assert data["destination_stop_id"] == 2
    assert data["include_unverified_transfers"] is False
    assert data["path"] == fake_path_result
    assert data["instructions"] == fake_instructions


def test_stop_based_journey_allows_unverified_transfers(
    client,
    monkeypatch,
    fake_graph,
    fake_path_result,
    fake_instructions,
):
    tracker = {}

    def fake_build_graph(db, verified_transfers_only=True):
        tracker["verified_only"] = verified_transfers_only
        return fake_graph

    monkeypatch.setattr(
        journeys,
        "build_transit_graph",
        fake_build_graph,
    )

    monkeypatch.setattr(
        journeys,
        "find_transit_path",
        lambda graph, origin, destination: fake_path_result,
    )

    monkeypatch.setattr(
        journeys,
        "generate_journey_instructions",
        lambda graph, path: fake_instructions,
    )

    response = client.post(
        "/api/v1/journeys/plan",
        json={
            "origin_stop_id": 1,
            "destination_stop_id": 2,
            "include_unverified_transfers": True,
        },
    )

    assert response.status_code == 200
    assert tracker["verified_only"] is False
    assert response.json()["include_unverified_transfers"] is True


def test_missing_origin_stop_returns_404(client):
    response = client.post(
        "/api/v1/journeys/plan",
        json={
            "origin_stop_id": 99,
            "destination_stop_id": 2,
        },
    )

    assert response.status_code == 404
    assert response.json()["detail"] == (
        "Origin stop not found or inactive."
    )


def test_inactive_origin_stop_returns_404(client):
    response = client.post(
        "/api/v1/journeys/plan",
        json={
            "origin_stop_id": 3,
            "destination_stop_id": 2,
        },
    )

    assert response.status_code == 404


def test_missing_destination_stop_returns_404(client):
    response = client.post(
        "/api/v1/journeys/plan",
        json={
            "origin_stop_id": 1,
            "destination_stop_id": 99,
        },
    )

    assert response.status_code == 404
    assert response.json()["detail"] == (
        "Destination stop not found or inactive."
    )


def test_origin_without_active_route_returns_422(
    client,
    monkeypatch,
):
    graph = nx.MultiDiGraph()
    graph.graph["stop_route_states"] = {2: {(2, 10)}}
    graph.add_node((2, 10))

    monkeypatch.setattr(
        journeys,
        "build_transit_graph",
        lambda db, verified_transfers_only=True: graph,
    )

    response = client.post(
        "/api/v1/journeys/plan",
        json={
            "origin_stop_id": 1,
            "destination_stop_id": 2,
        },
    )

    assert response.status_code == 422
    assert "Origin stop" in response.json()["detail"]


def test_destination_without_active_route_returns_422(
    client,
    monkeypatch,
):
    graph = nx.MultiDiGraph()
    graph.graph["stop_route_states"] = {1: {(1, 10)}}
    graph.add_node((1, 10))

    monkeypatch.setattr(
        journeys,
        "build_transit_graph",
        lambda db, verified_transfers_only=True: graph,
    )

    response = client.post(
        "/api/v1/journeys/plan",
        json={
            "origin_stop_id": 1,
            "destination_stop_id": 2,
        },
    )

    assert response.status_code == 422
    assert "Destination stop" in response.json()["detail"]


def test_no_transit_path_returns_404(
    client,
    monkeypatch,
    fake_graph,
):
    monkeypatch.setattr(
        journeys,
        "build_transit_graph",
        lambda db, verified_transfers_only=True: fake_graph,
    )

    def raise_no_path(graph, origin, destination):
        raise journeys.TransitPathNotFoundError(
            "No path found"
        )

    monkeypatch.setattr(
        journeys,
        "find_transit_path",
        raise_no_path,
    )

    response = client.post(
        "/api/v1/journeys/plan",
        json={
            "origin_stop_id": 1,
            "destination_stop_id": 2,
        },
    )

    assert response.status_code == 404
    assert response.json()["detail"] == (
        "No transit journey was found between these stops."
    )


def test_same_stop_ids_are_rejected(client):
    response = client.post(
        "/api/v1/journeys/plan",
        json={
            "origin_stop_id": 1,
            "destination_stop_id": 1,
        },
    )

    assert response.status_code == 422


def test_invalid_stop_id_is_rejected(client):
    response = client.post(
        "/api/v1/journeys/plan",
        json={
            "origin_stop_id": 0,
            "destination_stop_id": 2,
        },
    )

    assert response.status_code == 422


def test_coordinate_journey_success(client, monkeypatch):
    expected_result = {
        "status": "success",
        "total_journeys": 1,
        "journeys": [],
    }

    async def fake_planner(
        db,
        origin,
        destination,
        radius_m,
        candidate_limit,
        include_unverified_transfers,
    ):
        assert origin == (36.69438, -3.37238)
        assert destination == (36.70000, -3.37000)
        assert radius_m == 2000
        assert candidate_limit == 10
        assert include_unverified_transfers is False

        return expected_result

    monkeypatch.setattr(
        journeys,
        "plan_coordinate_journey",
        fake_planner,
    )

    response = client.post(
        "/api/v1/journeys/plan-coordinates",
        json={
            "origin_longitude": 36.69438,
            "origin_latitude": -3.37238,
            "destination_longitude": 36.70000,
            "destination_latitude": -3.37000,
        },
    )

    assert response.status_code == 200
    assert response.json() == expected_result


def test_coordinate_journey_passes_custom_parameters(
    client,
    monkeypatch,
):
    tracker = {}

    async def fake_planner(
        db,
        origin,
        destination,
        radius_m,
        candidate_limit,
        include_unverified_transfers,
    ):
        tracker["radius_m"] = radius_m
        tracker["candidate_limit"] = candidate_limit
        tracker["include_unverified_transfers"] = (
            include_unverified_transfers
        )

        return {"status": "success", "journeys": []}

    monkeypatch.setattr(
        journeys,
        "plan_coordinate_journey",
        fake_planner,
    )

    response = client.post(
        "/api/v1/journeys/plan-coordinates",
        json={
            "origin_longitude": 36.69438,
            "origin_latitude": -3.37238,
            "destination_longitude": 36.70000,
            "destination_latitude": -3.37000,
            "radius_m": 1500,
            "candidate_limit": 5,
            "include_unverified_transfers": True,
        },
    )

    assert response.status_code == 200
    assert tracker == {
        "radius_m": 1500,
        "candidate_limit": 5,
        "include_unverified_transfers": True,
    }


@pytest.mark.parametrize(
    "payload",
    [
        {
            "origin_longitude": 181,
            "origin_latitude": 0,
            "destination_longitude": 36.7,
            "destination_latitude": -3.37,
        },
        {
            "origin_longitude": 36.7,
            "origin_latitude": 91,
            "destination_longitude": 36.7,
            "destination_latitude": -3.37,
        },
        {
            "origin_longitude": 36.7,
            "origin_latitude": -3.37,
            "destination_longitude": 36.7,
            "destination_latitude": -91,
        },
        {
            "origin_longitude": 36.7,
            "origin_latitude": -3.37,
            "destination_longitude": 36.7,
            "destination_latitude": -3.37,
            "radius_m": 0,
        },
        {
            "origin_longitude": 36.7,
            "origin_latitude": -3.37,
            "destination_longitude": 36.7,
            "destination_latitude": -3.37,
            "candidate_limit": 51,
        },
    ],
)
def test_invalid_coordinate_request_returns_422(client, payload):
    response = client.post(
        "/api/v1/journeys/plan-coordinates",
        json=payload,
    )

    assert response.status_code == 422


def test_observation_schema_rejects_naive_departure_time():
    with pytest.raises(ValidationError):
        JourneyObservationCreate(
            route_id=1,
            from_stop_id=1,
            to_stop_id=2,
            departure_time="2026-11-17T08:00:00",
            duration_seconds=900,
        )
