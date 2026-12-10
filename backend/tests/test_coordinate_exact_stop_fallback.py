import pytest

from app.services.journey import access


@pytest.mark.anyio
async def test_exact_stop_coordinates_do_not_require_external_walking_router(
    monkeypatch,
):
    async def fail_route(*args, **kwargs):
        from app.services.routing.valhalla import ValhallaRoutingError
        raise ValhallaRoutingError("simulated unavailable router")

    monkeypatch.setattr(
        access,
        "find_nearby_stops",
        lambda **kwargs: [{
            "id": 2,
            "name": "Exact stop",
            "longitude": 36.8219,
            "latitude": -3.3869,
            "distance_m": 0,
            "is_verified": True,
        }],
    )
    monkeypatch.setattr(
        access.ValhallaProvider,
        "get_route",
        fail_route,
    )
    result = await access.find_walking_access_routes(
        db=object(),
        longitude=36.8219,
        latitude=-3.3869,
    )
    exact = next(item for item in result if item["id"] == 2)
    assert exact["routing_status"] == "success"
    assert exact["walking_distance_km"] == 0
    assert exact["walking_geometry"] is None
