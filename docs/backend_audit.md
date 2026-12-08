# FIKA Backend Final Audit

Audit date: 2026-12-05  
Scope: existing backend after Phase 1 P1 corrections. No Flutter or Phase 2 work was performed.

## Executive summary

The backend has working authentication, role-based authorization, transport CRUD, route-aware graph construction, stop-ID and coordinate-based journey planning, fare estimation, and safe health checks. The stop-ID integration defect is now fixed and covered by API-level regressions. The suite still emits two non-failing warnings: the Starlette/httpx TestClient deprecation warning and a pytest cache-directory warning.

The stop-ID journey integration now validates physical IDs through the graph's route-state index before invoking the existing route-aware pathfinder. The coordinate endpoint continues to use the same route-state lookup correctly.

## Findings

### Resolved — stop-ID journey planning now integrates with route-aware nodes

`backend/app/services/transit/graph.py:13-72` correctly creates nodes as `(stop_id, route_id)` and stores physical-stop lookup data separately. `backend/app/services/transit/pathfinder.py:21-43` correctly searches all route states for the physical origin and destination.

`backend/app/routers/journeys.py:76-96` now checks `graph.graph["stop_route_states"]` rather than graph node membership. Physical IDs remain the public API inputs; `find_transit_path` resolves each to all available `(stop_id, route_id)` states and selects the lowest-cost valid path. Regression coverage exercises multiple memberships, same-stop changes, explicit walking transfers, invalid IDs, and response serialization in `backend/tests/test_journey_api.py`.

### High — coordinate planning depends on an external routing service

`backend/app/services/journey/access.py:40-83` and `backend/app/services/journey/planner.py:233-268` call Valhalla for access and egress routing. A routing failure can produce `no_candidates`, and transfer routing is performed sequentially for each transfer. The API has no local routing fallback, timeout/retry policy at the journey layer, or cache. Mobile clients need explicit loading, timeout, and empty-state handling.

### Medium — same-stop provenance is technically known but semantically ambiguous

`backend/app/services/transit/graph.py:98-115` represents a same-stop route change as zero walking distance and a transfer, which is correct. It labels the distance provenance `recorded`, although the zero is derived from the graph topology rather than a stored transfer record. The contract below documents the actual emitted value; this should be clarified in a future approved change if clients need to distinguish topology-derived zero from stored distance.

### Medium — public transport discovery requires multiple calls

`GET /api/v1/routes/{route_id}/stops` returns `RouteStopResponse` records containing IDs and sequence, but not stop names or coordinates. A Flutter map must join each `stop_id` to `GET /api/v1/stops/{stop_id}` or separately load all stops. There is no route detail response that embeds its ordered stops.

### Medium — no passenger logout or token revocation

`backend/app/routers/auth.py:64-161` implements registration, login, and `/me`. There is no logout, refresh-token, server-side revocation, password reset, or password change endpoint. Access tokens are JWTs with a default 15-minute lifetime (`backend/app/services/auth/tokens.py:18-20`). Logout must therefore be client-side token deletion.

### Medium — management PATCH null handling is inconsistent outside P1 scope

The approved P1 null validation covers route, stop, and fare updates. `TransferUpdate` still types non-nullable database fields as nullable (`backend/app/schemas.py:242-250`), and `RouteStopUpdate` permits an explicit null sequence (`backend/app/schemas.py:212-214`). These are management/admin APIs rather than passenger MVP APIs, but clients should not send explicit null for required fields; behavior may be a silent no-op or a database error depending on the field.

### Low — response/error envelopes are not uniform

Successful responses are schema-specific, while FastAPI validation errors use the standard `{"detail": [...]}` shape and application errors generally use `{"detail": "..."}`. Some endpoint errors are 400, others 422, and duplicate/conflict cases are 409. Flutter should handle both string and list-valued `detail`.

### Low — health success exposes database metadata

`backend/app/main.py:75-101` returns the database name and PostGIS version on success. Failure is correctly a generic 503 and does not expose exception text. Consider whether database metadata should remain public before production deployment.

## Component verification

### Authentication and authorization

- Passwords use `pwdlib`'s recommended Argon2-based hasher (`backend/app/services/auth/security.py`).
- JWTs require `sub`, `iat`, `exp`, and `type=access`, use HS256, and default to 15 minutes (`backend/app/services/auth/tokens.py:36-71`).
- Inactive users receive 401 for bearer-protected routes.
- Authenticated users without the required role receive 403 (`backend/app/services/auth/dependencies.py:59-74`).
- Passenger registration is public; operator/admin/field-researcher roles are not self-selectable.

### Transport and graph

- Active route-stop memberships create route-state nodes and same-route ride edges.
- Same physical stop across routes creates directed `same_stop` transfer edges with transfer weight 5 and walking distance 0.
- Stored transfers remain directed and are included only when their route/stop memberships are valid.
- Unknown stored transfer distance remains `None`; recorded distance is retained; routing distance is marked `routed` in journey transfer details.
- Ride grouping, transfer counting, fare legs, and transit-duration legs consume connection metadata rather than assuming physical graph nodes.
- The stop-ID router guard now uses the route-state index and is covered at the API boundary.

### Fare and duration behavior

Fare estimation charges each continuous route leg once, requires a currently effective verified fare, and returns `fare_tzs: null` when any leg lacks a verified fare. Transit duration uses medians of verified observations for each route/from-stop/to-stop leg; unavailable estimates remain null.

### Database and health

- SQLAlchemy uses `connect_timeout=5` and `pool_pre_ping=True` (`backend/app/database.py:15-19`).
- `/health/db` returns 200 on a successful query and generic 503 on failure.
- Tests use the isolated `FIKA_TEST_DATABASE_URL` database guard and target `fika_test_db`.
- No migration files were changed by this audit.

## Performance considerations

1. The graph is rebuilt from database rows for each journey request. A cache or bounded graph snapshot may be needed as the network grows.
2. Coordinate planning makes sequential Valhalla calls for candidate access, egress, and transfers. This increases latency and external-service load.
3. `find_transit_path` evaluates every origin-state/destination-state pair. This is acceptable for a small network but should be measured at scale.
4. Stops, routes, and transfers use offset pagination with a maximum of 500; there are no cursors or stable snapshot semantics.

## OpenAPI verification

FastAPI generates OpenAPI 3.1 at `/openapi.json` and interactive documentation at `/docs`. The generated paths include the routers currently mounted in `backend/app/main.py`; this audit did not replace or manually generate an OpenAPI file.

## Audit conclusion

The backend is suitable for controlled Flutter integration through both journey-planning endpoints, discovery endpoints, authentication, and the documented response shapes. Remaining limitations are external Valhalla availability/latency, destination search/geocoding, and token lifecycle features.
