
from types import SimpleNamespace

import pytest

from app.services.journey import planner


def make_fare(fare_id: int, amount_tzs: float):
    return SimpleNamespace(
        id=fare_id,
        amount_tzs=amount_tzs,
    )


def ride(route_id: int, from_stop: int, to_stop: int):
    return {
        "kind": "ride",
        "route_id": route_id,
        "route_code": f"ROUTE-{route_id}",
        "route_name": f"Test Route {route_id}",
        "from_stop_id": from_stop,
        "to_stop_id": to_stop,
    }


def transfer(from_stop: int, to_stop: int):
    return {
        "kind": "transfer",
        "transfer_id": 1,
        "from_stop_id": from_stop,
        "to_stop_id": to_stop,
        "walking_distance_m": 150,
    }


def path(*connections):
    return {
        "connections": list(connections),
    }


def install_fare_lookup(monkeypatch, fares):
    calls = []

    def fake_get_effective_route_fare(
        db,
        route_id,
        verified_only=True,
    ):
        calls.append({
            "db": db,
            "route_id": route_id,
            "verified_only": verified_only,
        })

        return fares.get(route_id)

    monkeypatch.setattr(
        planner,
        "get_effective_route_fare",
        fake_get_effective_route_fare,
    )

    return calls


def test_direct_journey_charges_one_fare_for_multiple_stops(
    monkeypatch,
):
    db = object()

    calls = install_fare_lookup(
        monkeypatch,
        {
            1: make_fare(101, 700),
        },
    )

    result = planner.estimate_transit_fare(
        db,
        path(
            ride(1, 1, 2),
            ride(1, 2, 3),
            ride(1, 3, 4),
        ),
    )

    assert result["fare_tzs"] == 700
    assert result["fare_estimate_available"] is True

    assert len(result["fare_breakdown"]) == 1
    assert result["fare_breakdown"][0]["route_id"] == 1
    assert result["fare_breakdown"][0]["fare_tzs"] == 700

    # The route fare should only be retrieved once.
    assert len(calls) == 1
    assert calls[0]["route_id"] == 1
    assert calls[0]["verified_only"] is True


def test_journey_with_two_routes_adds_both_fares(
    monkeypatch,
):
    db = object()

    calls = install_fare_lookup(
        monkeypatch,
        {
            1: make_fare(101, 700),
            2: make_fare(102, 500),
        },
    )

    result = planner.estimate_transit_fare(
        db,
        path(
            ride(1, 1, 2),
            transfer(2, 3),
            ride(2, 3, 4),
        ),
    )

    assert result["fare_tzs"] == 1200
    assert result["fare_estimate_available"] is True

    assert len(result["fare_breakdown"]) == 2

    assert result["fare_breakdown"][0]["route_id"] == 1
    assert result["fare_breakdown"][0]["fare_tzs"] == 700

    assert result["fare_breakdown"][1]["route_id"] == 2
    assert result["fare_breakdown"][1]["fare_tzs"] == 500

    assert len(calls) == 2


def test_same_route_after_transfer_is_charged_as_a_new_leg(
    monkeypatch,
):
    db = object()

    calls = install_fare_lookup(
        monkeypatch,
        {
            1: make_fare(101, 700),
            2: make_fare(102, 500),
        },
    )

    result = planner.estimate_transit_fare(
        db,
        path(
            ride(1, 1, 2),
            transfer(2, 3),
            ride(2, 3, 4),
            transfer(4, 5),
            ride(1, 5, 6),
        ),
    )

    # Route 1 is charged twice because it is used in
    # two separate continuous journey legs.
    assert result["fare_tzs"] == 1900
    assert result["fare_estimate_available"] is True

    assert len(result["fare_breakdown"]) == 3

    assert [
        item["route_id"]
        for item in result["fare_breakdown"]
    ] == [1, 2, 1]

    # The database lookup for route 1 can be cached,
    # but its fare must still be added for both legs.
    assert len(calls) == 2


def test_missing_verified_fare_makes_total_unavailable(
    monkeypatch,
):
    db = object()

    install_fare_lookup(
        monkeypatch,
        {
            1: make_fare(101, 700),
            2: None,
        },
    )

    result = planner.estimate_transit_fare(
        db,
        path(
            ride(1, 1, 2),
            transfer(2, 3),
            ride(2, 3, 4),
        ),
    )

    assert result["fare_tzs"] is None
    assert result["fare_estimate_available"] is False

    assert len(result["fare_breakdown"]) == 2

    assert result["fare_breakdown"][0]["status"] == "estimated"

    assert (
        result["fare_breakdown"][1]["status"]
        == "verified_fare_unavailable"
    )


def test_unverified_fares_are_never_requested(
    monkeypatch,
):
    db = object()

    calls = install_fare_lookup(
        monkeypatch,
        {
            # Simulates the result of a verified-only lookup:
            # an unverified fare is not returned.
            1: None,
        },
    )

    result = planner.estimate_transit_fare(
        db,
        path(
            ride(1, 1, 2),
        ),
    )

    assert result["fare_tzs"] is None
    assert result["fare_estimate_available"] is False

    assert len(calls) == 1
    assert calls[0]["verified_only"] is True


def test_missing_database_session_does_not_break_estimation(
    monkeypatch,
):
    def unexpected_lookup(*args, **kwargs):
        pytest.fail(
            "Fare lookup must not run without a database session."
        )

    monkeypatch.setattr(
        planner,
        "get_effective_route_fare",
        unexpected_lookup,
    )

    result = planner.estimate_transit_fare(
        db=None,
        path_result=path(
            ride(1, 1, 2),
        ),
    )

    assert result["fare_tzs"] is None
    assert result["fare_estimate_available"] is False

    assert len(result["fare_breakdown"]) == 1

    assert (
        result["fare_breakdown"][0]["status"]
        == "verified_fare_unavailable"
    )
