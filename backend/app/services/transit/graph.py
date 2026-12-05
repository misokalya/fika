import networkx as nx

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Route, RouteStop, Stop, Transfer


RIDE_EDGE_WEIGHT = 1
TRANSFER_EDGE_WEIGHT = 5


def build_transit_graph(db: Session, verified_transfers_only: bool = True) -> nx.MultiDiGraph:
    """Build a route-aware directed graph of the active dala-dala network.

    Nodes are ``(stop_id, route_id)`` states. Ride edges cost one unit per
    segment; transfer edges cost ``TRANSFER_EDGE_WEIGHT`` units. These are
    topology costs, not travel-time or fare estimates.
    """
    graph = nx.MultiDiGraph()
    graph.graph["stop_metadata"] = {}
    graph.graph["stop_route_states"] = {}

    statement = (
        select(
            RouteStop.route_id,
            Route.code.label("route_code"),
            Route.name.label("route_name"),
            RouteStop.stop_id,
            RouteStop.sequence,
            RouteStop.destination_board,
            Stop.name.label("stop_name"),
            Stop.stop_type,
            Stop.is_verified,
            func.ST_X(Stop.location).label("longitude"),
            func.ST_Y(Stop.location).label("latitude"),
        )
        .join(Route, RouteStop.route_id == Route.id)
        .join(Stop, RouteStop.stop_id == Stop.id)
        .where(Route.is_active.is_(True), Stop.is_active.is_(True))
        .order_by(RouteStop.route_id, RouteStop.sequence)
    )
    rows = db.execute(statement).mappings().all()
    routes = {}

    for row in rows:
        stop_id = row["stop_id"]
        route_id = row["route_id"]
        state = (stop_id, route_id)
        graph.add_node(
            state,
            stop_id=stop_id,
            route_id=route_id,
            name=row["stop_name"],
            stop_type=row["stop_type"],
            is_verified=row["is_verified"],
            longitude=row["longitude"],
            latitude=row["latitude"],
            route_code=row["route_code"],
            route_name=row["route_name"],
            sequence=row["sequence"],
            destination_board=row["destination_board"],
        )
        graph.graph["stop_metadata"].setdefault(stop_id, {
            "id": stop_id,
            "name": row["stop_name"],
            "stop_type": row["stop_type"],
            "is_verified": row["is_verified"],
            "longitude": row["longitude"],
            "latitude": row["latitude"],
        })
        graph.graph["stop_route_states"].setdefault(stop_id, set()).add(state)
        routes.setdefault(route_id, []).append(row)

    for route_id, route_stops in routes.items():
        for current, following in zip(route_stops, route_stops[1:]):
            graph.add_edge(
                (current["stop_id"], route_id),
                (following["stop_id"], route_id),
                kind="ride",
                weight=RIDE_EDGE_WEIGHT,
                route_id=route_id,
                route_code=current["route_code"],
                route_name=current["route_name"],
                sequence_from=current["sequence"],
                sequence_to=following["sequence"],
                destination_board=current["destination_board"],
            )

    # Route changes at one physical stop are explicit directed transfers.
    for stop_id, states in graph.graph["stop_route_states"].items():
        for from_state in states:
            for to_state in states:
                if from_state == to_state:
                    continue
                from_data = graph.nodes[from_state]
                to_data = graph.nodes[to_state]
                graph.add_edge(
                    from_state,
                    to_state,
                    kind="transfer",
                    transfer_kind="same_stop",
                    weight=TRANSFER_EDGE_WEIGHT,
                    transfer_id=None,
                    from_route_id=from_state[1],
                    to_route_id=to_state[1],
                    walking_distance_m=0.0,
                    distance_provenance="recorded",
                    is_verified=True,
                    notes=None,
                    from_stop_id=stop_id,
                    to_stop_id=stop_id,
                    from_route_code=from_data["route_code"],
                    to_route_code=to_data["route_code"],
                )

    from_route = Route.__table__.alias("from_route")
    to_route = Route.__table__.alias("to_route")
    from_stop = Stop.__table__.alias("from_stop")
    to_stop = Stop.__table__.alias("to_stop")
    transfer_statement = (
        select(
            Transfer.id,
            Transfer.from_route_id,
            Transfer.to_route_id,
            Transfer.from_stop_id,
            Transfer.to_stop_id,
            Transfer.walking_distance_m,
            Transfer.is_verified,
            Transfer.notes,
        )
        .join(from_route, Transfer.from_route_id == from_route.c.id)
        .join(to_route, Transfer.to_route_id == to_route.c.id)
        .join(from_stop, Transfer.from_stop_id == from_stop.c.id)
        .join(to_stop, Transfer.to_stop_id == to_stop.c.id)
        .where(
            from_route.c.is_active.is_(True),
            to_route.c.is_active.is_(True),
            from_stop.c.is_active.is_(True),
            to_stop.c.is_active.is_(True),
        )
    )
    if verified_transfers_only:
        transfer_statement = transfer_statement.where(Transfer.is_verified.is_(True))

    for transfer in db.execute(transfer_statement).mappings().all():
        from_state = (transfer["from_stop_id"], transfer["from_route_id"])
        to_state = (transfer["to_stop_id"], transfer["to_route_id"])
        if from_state not in graph or to_state not in graph:
            continue
        graph.add_edge(
            from_state,
            to_state,
            kind="transfer",
            transfer_kind="walking",
            weight=TRANSFER_EDGE_WEIGHT,
            transfer_id=transfer["id"],
            from_route_id=transfer["from_route_id"],
            to_route_id=transfer["to_route_id"],
            walking_distance_m=transfer["walking_distance_m"],
            distance_provenance=(
                "recorded" if transfer["walking_distance_m"] is not None else "unknown"
            ),
            is_verified=transfer["is_verified"],
            notes=transfer["notes"],
            from_stop_id=transfer["from_stop_id"],
            to_stop_id=transfer["to_stop_id"],
        )

    return graph
