from statistics import median
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import JourneyObservation


def _median_or_none(values: list[int]) -> float | None:
    """Return the median of a non-empty list."""
    if not values:
        return None

    return round(float(median(values)), 2)


def _extract_ride_legs(path_result: dict) -> list[dict[str, Any]]:
    """
    Group consecutive ride connections into continuous route legs.

    A transfer or route change ends the current leg.
    """
    legs = []
    current_leg = None

    def finish_leg() -> None:
        nonlocal current_leg

        if current_leg is not None:
            legs.append(current_leg)
            current_leg = None

    for connection in path_result.get("connections", []):
        if connection.get("kind") != "ride":
            finish_leg()
            continue

        route_id = connection.get("route_id")

        if (
            current_leg is None
            or current_leg["route_id"] != route_id
        ):
            finish_leg()

            current_leg = {
                "route_id": route_id,
                "route_code": connection.get("route_code"),
                "route_name": connection.get("route_name"),
                "from_stop_id": connection["from_stop_id"],
                "to_stop_id": connection["to_stop_id"],
            }
        else:
            # Extend the continuous ride to the latest stop.
            current_leg["to_stop_id"] = connection["to_stop_id"]

    finish_leg()

    return legs


def estimate_transit_duration(
    db: Session | None,
    path_result: dict,
) -> dict[str, Any]:
    """
    Estimate in-vehicle and waiting times from verified observations.

    Observations must match the exact route, boarding stop and
    alighting stop of each continuous route leg.

    In-vehicle duration and waiting duration are estimated separately.
    The combined duration is only returned when both are available
    for every route leg.
    """
    legs = _extract_ride_legs(path_result)

    breakdown = []

    all_in_vehicle_available = bool(legs)
    all_waiting_available = bool(legs)

    total_in_vehicle_seconds = 0.0
    total_waiting_seconds = 0.0

    observation_cache = {}

    for leg in legs:
        route_id = leg["route_id"]
        from_stop_id = leg["from_stop_id"]
        to_stop_id = leg["to_stop_id"]

        cache_key = (
            route_id,
            from_stop_id,
            to_stop_id,
        )

        if cache_key not in observation_cache:
            if db is None or route_id is None:
                observation_cache[cache_key] = []
            else:
                statement = (
                    select(
                        JourneyObservation.duration_seconds,
                        JourneyObservation.wait_seconds,
                    )
                    .where(
                        JourneyObservation.route_id == route_id,
                        JourneyObservation.from_stop_id == from_stop_id,
                        JourneyObservation.to_stop_id == to_stop_id,
                        JourneyObservation.is_verified.is_(True),
                    )
                )

                observation_cache[cache_key] = (
                    db.execute(statement).all()
                )

        observations = observation_cache[cache_key]

        in_vehicle_values = [
            row.duration_seconds
            for row in observations
            if row.duration_seconds is not None
        ]

        waiting_values = [
            row.wait_seconds
            for row in observations
            if row.wait_seconds is not None
        ]

        in_vehicle_median = _median_or_none(in_vehicle_values)
        waiting_median = _median_or_none(waiting_values)

        if in_vehicle_median is None:
            all_in_vehicle_available = False
        else:
            total_in_vehicle_seconds += in_vehicle_median

        if waiting_median is None:
            all_waiting_available = False
        else:
            total_waiting_seconds += waiting_median

        breakdown.append({
            **leg,
            "in_vehicle_duration_seconds": in_vehicle_median,
            "waiting_duration_seconds": waiting_median,
            "observation_count": len(in_vehicle_values),
            "waiting_observation_count": len(waiting_values),
            "status": (
                "estimated"
                if in_vehicle_median is not None
                else "verified_observation_unavailable"
            ),
        })

    in_vehicle_total = (
        round(total_in_vehicle_seconds, 2)
        if all_in_vehicle_available
        else None
    )

    waiting_total = (
        round(total_waiting_seconds, 2)
        if all_waiting_available
        else None
    )

    combined_total = (
        round(in_vehicle_total + waiting_total, 2)
        if (
            in_vehicle_total is not None
            and waiting_total is not None
        )
        else None
    )

    return {
        "in_vehicle_duration_seconds": in_vehicle_total,
        "waiting_duration_seconds": waiting_total,
        "duration_seconds": combined_total,
        "duration_estimate_available": (
            combined_total is not None
        ),
        "in_vehicle_estimate_available": (
            in_vehicle_total is not None
        ),
        "waiting_estimate_available": (
            waiting_total is not None
        ),
        "route_leg_count": len(legs),
        "observation_breakdown": breakdown,
    }