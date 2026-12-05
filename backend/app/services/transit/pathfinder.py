
import networkx as nx


class TransitPathNotFoundError(Exception):
    """Raised when no transit path exists between two stops."""


def find_transit_path(
    graph: nx.MultiDiGraph,
    origin_stop_id: int,
    destination_stop_id: int,
) -> dict:
    """
    Find a directed path between two stops in the FIKA transit graph.

    This version uses edge weights for structural pathfinding.
    It does not calculate real journey time or fare.
    """

    states = graph.graph.get("stop_route_states", {})
    origin_states = states.get(origin_stop_id, set())
    destination_states = states.get(destination_stop_id, set())
    if not origin_states or not destination_states:
        raise TransitPathNotFoundError(
            f"No transit path exists from stop "
            f"{origin_stop_id} to stop {destination_stop_id}."
        )

    best_path = None
    best_cost = None
    for source in origin_states:
        for target in destination_states:
            try:
                candidate = nx.shortest_path(
                    graph, source=source, target=target, weight="weight"
                )
                candidate_cost = nx.path_weight(graph, candidate, weight="weight")
            except nx.NetworkXNoPath:
                continue
            if best_cost is None or candidate_cost < best_cost:
                best_path = candidate
                best_cost = candidate_cost

    if best_path is None:
        raise TransitPathNotFoundError(
            f"No transit path exists from stop "
            f"{origin_stop_id} to stop {destination_stop_id}."
        )

    connections = []

    for from_state, to_state in zip(best_path, best_path[1:]):
        edge_options = graph.get_edge_data(from_state, to_state)

        if not edge_options:
            raise TransitPathNotFoundError(
                f"Missing connection between stops "
                f"{from_state} and {to_state}."
            )

        # Select the lowest-weight connection if parallel edges exist.
        edge_data = min(
            edge_options.values(),
            key=lambda edge: edge.get("weight", 1),
        )

        connections.append({
            "from_stop_id": from_state[0],
            "to_stop_id": to_state[0],
            "from_route_id": from_state[1],
            "to_route_id": to_state[1],
            **edge_data,
        })

    stop_path = [state[0] for state in best_path]

    return {
        "origin_stop_id": origin_stop_id,
        "destination_stop_id": destination_stop_id,
        "stops": stop_path,
        "connections": connections,
        "total_connections": len(connections),
        "ride_connections": sum(
            edge["kind"] == "ride" for edge in connections
        ),
        "transfer_connections": sum(
            edge["kind"] == "transfer" for edge in connections
        ),
    }
