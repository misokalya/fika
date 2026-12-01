from types import SimpleNamespace

from app.services.journey.transit_duration import (
    _extract_ride_legs,
    estimate_transit_duration,
)


def ride(
    from_stop_id,
    to_stop_id,
    route_id=1,
):
    return {
        "kind": "ride",
        "route_id": route_id,
        "route_code": f"ROUTE-{route_id}",
        "route_name": f"Test Route {route_id}",
        "from_stop_id": from_stop_id,
        "to_stop_id": to_stop_id,
    }


def transfer(from_stop_id, to_stop_id):
    return {
        "kind": "transfer",
        "from_stop_id": from_stop_id,
        "to_stop_id": to_stop_id,
    }


def path(*connections):
    return {"connections": list(connections)}


class FakeResult:
    def __init__(self, rows):
        self.rows = rows

    def all(self):
        return self.rows


class FakeDB:
    def __init__(self, result_sets):
        self.result_sets = list(result_sets)
        self.statements = []

    def execute(self, statement):
        self.statements.append(statement)

        rows = self.result_sets.pop(0)
        return FakeResult(rows)


def observation(duration, wait):
    return SimpleNamespace(
        duration_seconds=duration,
        wait_seconds=wait,
    )


def test_consecutive_edges_on_same_route_form_one_leg():
    result = _extract_ride_legs(
        path(
            ride(1, 2),
            ride(2, 3),
            ride(3, 4),
        )
    )

    assert len(result) == 1
    assert result[0]["route_id"] == 1
    assert result[0]["from_stop_id"] == 1
    assert result[0]["to_stop_id"] == 4


def test_transfer_splits_route_legs():
    result = _extract_ride_legs(
        path(
            ride(1, 2, route_id=1),
            transfer(2, 3),
            ride(3, 4, route_id=2),
        )
    )

    assert len(result) == 2
    assert result[0]["route_id"] == 1
    assert result[1]["route_id"] == 2


def test_estimator_uses_median_for_in_vehicle_and_waiting_time():
    db = FakeDB([[
        observation(400, 50),
        observation(420, 60),
        observation(500, 70),
    ]])

    result = estimate_transit_duration(
        db=db,
        path_result=path(ride(1, 2)),
    )

    assert result["in_vehicle_duration_seconds"] == 420
    assert result["waiting_duration_seconds"] == 60
    assert result["duration_seconds"] == 480
    assert result["duration_estimate_available"] is True
    assert result["observation_breakdown"][0][
        "observation_count"
    ] == 3


def test_missing_verified_observations_return_unavailable_estimate():
    db = FakeDB([[]])

    result = estimate_transit_duration(
        db=db,
        path_result=path(ride(1, 2)),
    )

    assert result["in_vehicle_duration_seconds"] is None
    assert result["waiting_duration_seconds"] is None
    assert result["duration_seconds"] is None
    assert result["duration_estimate_available"] is False


def test_waiting_estimate_can_be_unavailable_independently():
    db = FakeDB([[
        observation(400, None),
        observation(420, None),
    ]])

    result = estimate_transit_duration(
        db=db,
        path_result=path(ride(1, 2)),
    )

    assert result["in_vehicle_duration_seconds"] == 410
    assert result["waiting_duration_seconds"] is None
    assert result["duration_seconds"] is None
    assert result["in_vehicle_estimate_available"] is True
    assert result["waiting_estimate_available"] is False


def test_all_route_legs_must_have_estimates_for_complete_total():
    db = FakeDB([
        [
            observation(400, 50),
            observation(420, 60),
        ],
        [],
    ])

    result = estimate_transit_duration(
        db=db,
        path_result=path(
            ride(1, 2, route_id=1),
            transfer(2, 3),
            ride(3, 4, route_id=2),
        ),
    )

    assert result["in_vehicle_duration_seconds"] is None
    assert result["waiting_duration_seconds"] is None
    assert result["duration_seconds"] is None
    assert result["route_leg_count"] == 2


def test_estimator_handles_missing_database_session():
    result = estimate_transit_duration(
        db=None,
        path_result=path(ride(1, 2)),
    )

    assert result["duration_seconds"] is None
    assert result["duration_estimate_available"] is False