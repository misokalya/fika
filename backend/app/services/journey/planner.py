
import math
from typing import Any

from sqlalchemy.orm import Session

from app.services.fares.dala_dala import get_effective_route_fare
from app.services.journey.access import find_walking_access_routes
from app.services.journey.nearby_stops import find_nearby_stops
from app.services.journey.ranking import rank_journeys
from app.services.routing.mode_config import get_mode_config
from app.services.routing.valhalla import (
    ValhallaProvider,
    ValhallaRoutingError,
)
from app.services.transit.graph import build_transit_graph
from app.services.transit.pathfinder import (
    find_transit_path,
    TransitPathNotFoundError,
)
from app.services.transit.instructions import (
    generate_journey_instructions,
)

from app.services.journey.transit_duration import (
    estimate_transit_duration,
)


def estimate_transit_fare(
    db: Session,
    path_result: dict,
) -> dict[str, Any]:
    """
    Estimate the total dala-dala fare for a transit path.

    A continuous ride on the same route is charged once.
    A transfer starts a new fare leg, even if the passenger
    later boards the same route again.

    Only currently effective, verified fares are used.

    If any route leg has no verified effective fare, the
    overall fare is returned as None to avoid presenting
    an incomplete total.
    """

    fare_breakdown = []
    total_fare = 0.0
    all_fares_available = True

    fare_cache = {}

    # Use a unique sentinel so that None remains a valid
    # value to detect and report a missing route ID.
    no_active_leg = object()
    current_leg_route_id = no_active_leg
    current_leg_route_code = None
    current_leg_route_name = None

    def add_fare_leg(
        route_id: int | None,
        route_code: str | None = None,
        route_name: str | None = None,
    ) -> None:
        nonlocal total_fare, all_fares_available

        if route_id is None:
            fare_breakdown.append({
                "route_id": None,
                "route_code": route_code,
                "route_name": route_name,
                "fare_id": None,
                "fare_tzs": None,
                "status": "route_id_missing",
            })

            all_fares_available = False
            return

        if route_id not in fare_cache:
            if db is None:
                fare_cache[route_id] = None
            else:
                fare_cache[route_id] = get_effective_route_fare(
                    db=db,
                    route_id=route_id,
                    verified_only=True,
                )

        fare = fare_cache[route_id]

        if fare is None:
            fare_breakdown.append({
                "route_id": route_id,
                "route_code": route_code,
                "route_name": route_name,
                "fare_id": None,
                "fare_tzs": None,
                "status": "verified_fare_unavailable",
            })

            all_fares_available = False
            return

        amount = float(fare.amount_tzs)
        total_fare += amount

        fare_breakdown.append({
            "route_id": route_id,
            "route_code": route_code,
            "route_name": route_name,
            "fare_id": fare.id,
            "fare_tzs": amount,
            "status": "estimated",
        })

    for connection in path_result["connections"]:

        if connection["kind"] == "transfer":
            # A transfer ends the current fare leg.
            current_leg_route_id = no_active_leg
            current_leg_route_code = None
            current_leg_route_name = None
            continue

        if connection["kind"] != "ride":
            continue

        route_id = connection.get("route_id")
        route_code = connection.get("route_code")
        route_name = connection.get("route_name")

        # Charge once when beginning a new route leg.
        if route_id != current_leg_route_id:
            add_fare_leg(
                route_id=route_id,
                route_code=route_code,
                route_name=route_name,
            )

        current_leg_route_id = route_id
        current_leg_route_code = route_code
        current_leg_route_name = route_name

    return {
        "fare_tzs": (
            round(total_fare, 2)
            if all_fares_available
            else None
        ),
        "fare_breakdown": fare_breakdown,
        "fare_estimate_available": all_fares_available,
    }


async def plan_coordinate_journey(
    db: Session,
    origin: tuple[float, float],
    destination: tuple[float, float],
    radius_m: float = 2000,
    candidate_limit: int = 10,
    include_unverified_transfers: bool = False,
) -> dict[str, Any]:
    """
    Plan a walking -> dala-dala -> walking journey.

    Coordinates use (longitude, latitude).

    Access, egress and transfer walking routes use Valhalla.
    Recorded transfer distances are preserved as fallback values.

    Transit fares use currently effective, verified route-level
    fares. Each continuous route leg is charged once.

    Transit duration is not yet estimated.
    """

    origin_lon, origin_lat = origin
    destination_lon, destination_lat = destination

    # --------------------------------------------------
    # 1. Find reachable boarding stops near the origin
    # --------------------------------------------------

    boarding_candidates = await find_walking_access_routes(
        db=db,
        longitude=origin_lon,
        latitude=origin_lat,
        radius_m=radius_m,
        limit=candidate_limit,
    )

    boarding_candidates = [
        stop
        for stop in boarding_candidates
        if stop["routing_status"] == "success"
    ]

    if not boarding_candidates:
        return {
            "status": "no_candidates",
            "message": (
                "No reachable boarding stops were found near the origin."
            ),
            "journeys": [],
        }

    # --------------------------------------------------
    # 2. Find possible alighting stops near destination
    # --------------------------------------------------

    alighting_candidates = find_nearby_stops(
        db=db,
        longitude=destination_lon,
        latitude=destination_lat,
        radius_m=radius_m,
        limit=candidate_limit,
    )

    if not alighting_candidates:
        return {
            "status": "no_candidates",
            "message": (
                "No active dala-dala stops were found near the destination."
            ),
            "journeys": [],
        }

    # --------------------------------------------------
    # 3. Calculate walking egress routes
    # --------------------------------------------------

    walking_config = get_mode_config("walking")
    provider = ValhallaProvider()

    routed_alighting_candidates = []

    for stop in alighting_candidates:
        try:
            egress_route = await provider.get_route(
                origin=(
                    stop["longitude"],
                    stop["latitude"],
                ),
                destination=(
                    destination_lon,
                    destination_lat,
                ),
                costing=walking_config["costing"],
            )

            routed_alighting_candidates.append({
                **stop,
                "routing_status": "success",
                "walking_distance_km": egress_route["distance_km"],
                "walking_duration_seconds": (
                    egress_route["duration_seconds"]
                ),
                "walking_duration_minutes": (
                    egress_route["duration_minutes"]
                ),
                "walking_geometry": egress_route["geometry"],
            })

        except ValhallaRoutingError:
            # Only exact mapped coordinates can safely fall back to a
            # zero-length egress leg; no street geometry is fabricated.
            if db is not None and (
                math.isclose(destination_lon, stop["longitude"], abs_tol=1e-7)
                and math.isclose(destination_lat, stop["latitude"], abs_tol=1e-7)
            ):
                routed_alighting_candidates.append({
                    **stop,
                    "routing_status": "success",
                    "walking_distance_km": 0.0,
                    "walking_duration_seconds": 0.0,
                    "walking_duration_minutes": 0.0,
                    "walking_geometry": None,
                    "walking_provider": "exact_stop_coordinate",
                })
                continue
            continue

    if not routed_alighting_candidates:
        return {
            "status": "no_candidates",
            "message": (
                "No usable walking routes were found "
                "from nearby alighting stops."
            ),
            "journeys": [],
        }

    # --------------------------------------------------
    # 4. Build the dala-dala transit graph
    # --------------------------------------------------

    graph = build_transit_graph(
        db,
        verified_transfers_only=not include_unverified_transfers,
    )

    # --------------------------------------------------
    # 5. Generate candidate journeys
    # --------------------------------------------------

    journeys = []

    for boarding_stop in boarding_candidates:

        boarding_id = boarding_stop["id"]

        graph_stop_states = graph.graph.get("stop_route_states")
        if (
            (graph_stop_states is not None and boarding_id not in graph_stop_states)
            or (graph_stop_states is None and boarding_id not in graph)
        ):
            continue

        for alighting_stop in routed_alighting_candidates:

            alighting_id = alighting_stop["id"]

            if (
                (graph_stop_states is not None and alighting_id not in graph_stop_states)
                or (graph_stop_states is None and alighting_id not in graph)
            ):
                continue

            if boarding_id == alighting_id:
                continue

            try:
                path_result = find_transit_path(
                    graph,
                    boarding_id,
                    alighting_id,
                )

            except TransitPathNotFoundError:
                continue

            # Every valid FIKA transit journey must contain
            # at least one actual dala-dala ride.
            if path_result["ride_connections"] < 1:
                continue

            instructions = generate_journey_instructions(
                graph,
                path_result,
            )

            # --------------------------------------------------
            # 6. Estimate transit fare
            # --------------------------------------------------

            fare_estimate = estimate_transit_fare(
                db=db,
                path_result=path_result,
            )

            transit_duration_estimate = estimate_transit_duration(
                db=db,
                path_result=path_result,
            )

            # --------------------------------------------------
            # 7. Calculate access and egress walking metrics
            # --------------------------------------------------

            access_seconds = boarding_stop[
                "walking_duration_seconds"
            ]

            egress_seconds = alighting_stop[
                "walking_duration_seconds"
            ]

            access_distance_m = (
                boarding_stop["walking_distance_km"] * 1000
            )

            egress_distance_m = (
                alighting_stop["walking_distance_km"] * 1000
            )

            # --------------------------------------------------
            # 8. Calculate pedestrian routes between transfers
            # --------------------------------------------------

            transfer_walking_distance_m = 0.0
            transfer_walking_distance_known = True
            transfer_walking_duration_seconds = 0.0

            transfer_walks = []
            all_transfers_routed = True

            for connection in path_result["connections"]:

                if connection["kind"] != "transfer":
                    continue

                from_stop_id = connection["from_stop_id"]
                to_stop_id = connection["to_stop_id"]

                if "stop_metadata" in graph.graph:
                    from_node = graph.graph["stop_metadata"][from_stop_id]
                    to_node = graph.graph["stop_metadata"][to_stop_id]
                else:
                    from_node = graph.nodes[from_stop_id]
                    to_node = graph.nodes[to_stop_id]
                recorded_distance = connection.get("walking_distance_m")

                if connection.get("transfer_kind") == "same_stop":
                    transfer_walks.append({
                        "transfer_id": None,
                        "from_stop_id": from_stop_id,
                        "to_stop_id": to_stop_id,
                        "recorded_distance_m": 0.0,
                        "routed_distance_m": None,
                        "effective_distance_m": 0.0,
                        "distance_provenance": "recorded",
                        "duration_seconds": 0.0,
                        "geometry": None,
                        "routing_status": "same_stop",
                    })
                    continue

                try:
                    transfer_route = await provider.get_route(
                        origin=(
                            from_node["longitude"],
                            from_node["latitude"],
                        ),
                        destination=(
                            to_node["longitude"],
                            to_node["latitude"],
                        ),
                        costing=walking_config["costing"],
                    )

                    routed_distance_m = (
                        transfer_route["distance_km"] * 1000
                    )

                    routed_duration_seconds = (
                        transfer_route["duration_seconds"]
                    )

                    # A zero-distance route between distinct transfer stops
                    # is treated as a coordinate mismatch, regardless of
                    # whether a recorded distance is available.
                    if routed_distance_m <= 0:
                        effective_distance_m = recorded_distance
                        effective_duration_seconds = None
                        routing_status = "coordinate_mismatch"

                        all_transfers_routed = False

                    else:
                        effective_distance_m = routed_distance_m
                        effective_duration_seconds = (
                            routed_duration_seconds
                        )
                        routing_status = "success"

                    if effective_distance_m is None:
                        transfer_walking_distance_known = False
                    else:
                        transfer_walking_distance_m += effective_distance_m

                    if effective_duration_seconds is not None:
                        transfer_walking_duration_seconds += (
                            effective_duration_seconds
                        )

                    transfer_walks.append({
                        "transfer_id": connection["transfer_id"],
                        "from_stop_id": from_stop_id,
                        "to_stop_id": to_stop_id,
                        "recorded_distance_m": recorded_distance,
                        "routed_distance_m": round(
                            routed_distance_m, 2
                        ),
                        "effective_distance_m": round(
                            effective_distance_m, 2
                        ) if effective_distance_m is not None else None,
                        "distance_provenance": (
                            "routed" if routing_status == "success"
                            else "recorded" if recorded_distance is not None
                            else "unknown"
                        ),
                        "duration_seconds": (
                            effective_duration_seconds
                        ),
                        "geometry": (
                            transfer_route["geometry"]
                            if routing_status == "success"
                            else None
                        ),
                        "routing_status": routing_status,
                    })

                except ValhallaRoutingError:

                    # Preserve recorded distance if routing fails.
                    all_transfers_routed = False

                    if recorded_distance is None:
                        transfer_walking_distance_known = False
                    else:
                        transfer_walking_distance_m += recorded_distance

                    transfer_walks.append({
                        "transfer_id": connection["transfer_id"],
                        "from_stop_id": from_stop_id,
                        "to_stop_id": to_stop_id,
                        "recorded_distance_m": recorded_distance,
                        "routed_distance_m": None,
                        "effective_distance_m": recorded_distance,
                        "distance_provenance": (
                            "recorded" if recorded_distance is not None else "unknown"
                        ),
                        "duration_seconds": None,
                        "geometry": None,
                        "routing_status": "unavailable",
                    })

            # --------------------------------------------------
            # 9. Calculate complete walking metrics
            # --------------------------------------------------

            total_walking_distance_m = (
                access_distance_m + egress_distance_m + transfer_walking_distance_m
                if transfer_walking_distance_known else None
            )

            # Do not report a complete duration if any transfer
            # walking route has an unknown duration.
            total_walking_duration_seconds = (
                access_seconds
                + egress_seconds
                + transfer_walking_duration_seconds
                if all_transfers_routed
                else None
            )

            # --------------------------------------------------
            # 10. Assemble journey result
            # --------------------------------------------------

            journeys.append({
                "boarding_stop": {
                    "id": boarding_stop["id"],
                    "name": boarding_stop["name"],
                    "is_verified": boarding_stop["is_verified"],
                },

                "alighting_stop": {
                    "id": alighting_stop["id"],
                    "name": alighting_stop["name"],
                    "is_verified": alighting_stop["is_verified"],
                },

                "access": {
                    "mode": "walking",
                    "distance_m": round(access_distance_m, 2),
                    "distance_provenance": "routed",
                    "duration_seconds": access_seconds,
                    "duration_minutes": round(
                        access_seconds / 60, 2
                    ),
                    "geometry": boarding_stop["walking_geometry"],
                },

                "transit": {
                    "mode": "dala_dala",
                    "path": path_result,
                    "instructions": instructions,

                    "duration_seconds": (
                        transit_duration_estimate["duration_seconds"]
                    ),
                    "in_vehicle_duration_seconds": (
                        transit_duration_estimate[
                            "in_vehicle_duration_seconds"
                        ]
                    ),
                    "waiting_duration_seconds": (
                        transit_duration_estimate[
                            "waiting_duration_seconds"
                        ]
                    ),
                    "duration_estimate_available": (
                        transit_duration_estimate[
                            "duration_estimate_available"
                        ]
                    ),
                    "duration_estimation": transit_duration_estimate,

                    "fare_tzs": fare_estimate["fare_tzs"],
                    "fare_breakdown": fare_estimate["fare_breakdown"],
                    "fare_estimate_available": (
                        fare_estimate["fare_estimate_available"]
                    ),
                },

                "transfer_walks": transfer_walks,

                "egress": {
                    "mode": "walking",
                    "distance_m": round(egress_distance_m, 2),
                    "distance_provenance": "routed",
                    "duration_seconds": egress_seconds,
                    "duration_minutes": round(
                        egress_seconds / 60, 2
                    ),
                    "geometry": alighting_stop["walking_geometry"],
                },

                "metrics": {
                    "access_walking_distance_m": round(
                        access_distance_m, 2
                    ),
                    "egress_walking_distance_m": round(
                        egress_distance_m, 2
                    ),
                    "transfer_walking_distance_m": (
                        round(transfer_walking_distance_m, 2)
                        if transfer_walking_distance_known else None
                    ),
                    "total_walking_distance_m": (
                        round(total_walking_distance_m, 2)
                        if total_walking_distance_m is not None else None
                    ),
                    "access_walking_distance_provenance": "routed",
                    "egress_walking_distance_provenance": "routed",
                    "transfer_walking_distance_provenance": (
                        "routed" if transfer_walking_distance_known and transfer_walks
                        and all(w["distance_provenance"] == "routed" for w in transfer_walks)
                        else "recorded" if transfer_walking_distance_known
                        else "unknown"
                    ),
                    "total_walking_distance_provenance": (
                        "unknown" if total_walking_distance_m is None
                        else "routed" if not transfer_walks or all(
                            w["distance_provenance"] == "routed" for w in transfer_walks
                        ) else "recorded"
                    ),
                    "access_egress_duration_seconds": (
                        access_seconds + egress_seconds
                    ),
                    "transfer_walking_duration_seconds": (
                        round(
                            transfer_walking_duration_seconds, 2
                        )
                        if all_transfers_routed
                        else None
                    ),
                    "total_walking_duration_seconds": (
                        round(
                            total_walking_duration_seconds, 2
                        )
                        if total_walking_duration_seconds is not None
                        else None
                    ),
                    "total_walking_duration_minutes": (
                        round(
                            total_walking_duration_seconds / 60, 2
                        )
                        if total_walking_duration_seconds is not None
                        else None
                    ),
                    "transfer_count": (
                        path_result["transfer_connections"]
                    ),
                },
            })

    # --------------------------------------------------
    # 11. Rank candidate journeys
    # --------------------------------------------------

    ranked_journeys = rank_journeys(journeys)

    if not ranked_journeys:
        return {
            "status": "no_journey_found",
            "message": (
                "Nearby boarding and alighting stops were found, "
                "but no connected dala-dala journey was available."
            ),
            "journeys": [],
        }

    # --------------------------------------------------
    # 12. Return final journey-planning response
    # --------------------------------------------------

    return {
        "status": "success",

        "origin": {
            "longitude": origin_lon,
            "latitude": origin_lat,
        },

        "destination": {
            "longitude": destination_lon,
            "latitude": destination_lat,
        },

        "include_unverified_transfers": (
            include_unverified_transfers
        ),

        "ranking_method": (
            "Walking time, then transfer count, "
            "then walking distance."
        ),

        "estimation_notes": {
            "walking": (
                "Access and egress calculated using Valhalla "
                "pedestrian routing. Transfer walking routes are "
                "also calculated using Valhalla when available."
            ),
            "transfer_distance": (
                "Routed transfer distance is used when available. "
                "Recorded distance is used as a fallback."
            ),
            "transit_duration": (
                "In-vehicle and waiting-time estimates use the median "
                "of verified observations matching the exact route, "
                "boarding stop and alighting stop. The combined transit "
                "duration is available only when both estimates exist "
                "for every route leg."
            ),
            "fare": (
                "Route-level fare estimates use currently effective, "
                "verified fares. Each continuous route leg is charged "
                "once. If a verified fare is unavailable for any leg, "
                "the total fare estimate is returned as null."
            ),
        },

        "total_journeys": len(ranked_journeys),
        "journeys": ranked_journeys,
    }
