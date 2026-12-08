# FIKA Flutter API Contract

This contract describes the current FastAPI implementation. Base URL is deployment-specific; append the paths below. FastAPI also exposes `/openapi.json` and `/docs`.

## Conventions

- Coordinates are longitude/latitude. Route `path` coordinates are `[longitude, latitude]` pairs.
- Distances are metres unless a field ends in `_km`; durations are seconds unless a field ends in `_minutes`.
- Bearer authentication: `Authorization: Bearer <access_token>`.
- Standard application error: `{"detail": "message"}`. Validation errors are `{"detail": [{"loc": [...], "msg": "...", "type": "..."}]}`.
- Access tokens are short-lived JWTs. There is no refresh or logout endpoint.

## Authentication

### Register

`POST /api/v1/auth/register` — public. Body:

```json
{"username":"amina_1","email":"amina@example.com","password":"correct-horse-123"}
```

Constraints: username 3–50 characters, normalized lowercase and limited to `[a-z0-9_]`; email must be valid; password 8–128 characters. `201` response:

```json
{"id":12,"username":"amina_1","email":"amina@example.com","role":"passenger","is_active":true}
```

Errors: 409 if username/email exists; 422 for validation.

### Login

`POST /api/v1/auth/login` — public. Body:

```json
{"email":"amina@example.com","password":"correct-horse-123"}
```

`200`:

```json
{"access_token":"<jwt>","token_type":"bearer"}
```

Errors: 401 invalid credentials, 403 inactive account, 422 invalid body.

### Current user

`GET /api/v1/auth/me` — bearer required. `200` returns the user object shown above. Missing, invalid, expired, or inactive credentials return 401.

### Logout / refresh

**NOT IMPLEMENTED.** Delete the token locally on logout. There is no refresh-token endpoint.

## Transport discovery

### List stops

`GET /api/v1/stops` — public.

Query: `skip` default 0, minimum 0; `limit` default 100, 1–500; `active_only` default true; `verified_only` default false.

`200`:

```json
[{"id":1,"name":"Clock Tower","description":null,"stop_type":"informal","latitude":-3.3869,"longitude":36.8219,"is_verified":true,"is_active":true,"created_at":"2026-01-01T10:00:00Z"}]
```

### Get stop

`GET /api/v1/stops/{stop_id}` — public. `200` returns one stop object. Errors: 404 or 422 for an invalid path parameter.

### List routes

`GET /api/v1/routes` — public.

Query: `skip` default 0; `limit` 1–500, default 100; `active_only` default true. Invalid pagination returns 400.

`200` route example:

```json
[{"id":1,"code":"AR-01","name":"Town - Njiro","description":null,"is_active":true,"created_at":"2026-01-01T10:00:00Z","path":[[36.8219,-3.3869],[36.825,-3.39]]}]
```

### Get route

`GET /api/v1/routes/{route_id}` — public. `200` returns one route object; 404 if absent.

### List route stops

`GET /api/v1/routes/{route_id}/stops` — public. Ordered by `sequence`:

```json
[{"id":101,"route_id":1,"stop_id":1,"sequence":1,"destination_board":"Njiro"}]
```

The response does not include stop names or coordinates. Load the corresponding stop records separately.

### Get route-stop assignment

`GET /api/v1/route-stops/{route_stop_id}` — public. Same response shape as above.

### List transfers

`GET /api/v1/transfers` — public.

Query: optional `from_route_id`, `to_route_id`; `verified_only` default false; `skip` default 0; `limit` 1–500, default 100.

`200`:

```json
[{"id":10,"from_route_id":1,"to_route_id":2,"from_stop_id":5,"to_stop_id":8,"walking_distance_m":150.0,"is_verified":true,"notes":"Use the crossing."}]
```

Unknown walking distance is `null`. Same-stop route-state transfers created internally by the graph do not have database transfer IDs and are not returned by this endpoint.

### Get transfer

`GET /api/v1/transfers/{transfer_id}` — public. Errors: 404 or 422.

## Journey planning

### Plan by stop IDs

`POST /api/v1/journeys/plan` — public. Physical stop IDs are resolved through the route-state index; graph nodes remain `(stop_id, route_id)` states.

Body:

```json
{"origin_stop_id":1,"destination_stop_id":8,"include_unverified_transfers":false}
```

IDs must be positive and different. A successful intended response is:

```json
{
  "status":"success",
  "origin_stop_id":1,
  "destination_stop_id":8,
  "include_unverified_transfers":false,
  "path":{
    "origin_stop_id":1,
    "destination_stop_id":8,
    "stops":[1,5,5,8],
    "connections":[
      {"from_stop_id":1,"to_stop_id":5,"from_route_id":1,"to_route_id":1,"kind":"ride","route_id":1,"route_code":"AR-01","route_name":"Town - Njiro","weight":1},
      {"from_stop_id":5,"to_stop_id":5,"from_route_id":1,"to_route_id":2,"kind":"transfer","transfer_kind":"same_stop","transfer_id":null,"walking_distance_m":0.0,"distance_provenance":"recorded","weight":5},
      {"from_stop_id":5,"to_stop_id":8,"from_route_id":2,"to_route_id":2,"kind":"ride","route_id":2,"route_code":"AR-02","route_name":"Soko Kuu - Njiro","weight":1}
    ],
    "total_connections":3,
    "ride_connections":2,
    "transfer_connections":1
  },
  "instructions":{"steps":[],"total_steps":0,"ride_steps":0,"transfer_steps":0}
}
```

The example is illustrative of the actual fields; exact ride metadata depends on database records. Errors: 404 inactive stop/no path; 422 invalid body or no route-state membership.

### Plan by coordinates — mobile MVP endpoint

`POST /api/v1/journeys/plan-coordinates` — public. Body:

```json
{"origin_longitude":36.8219,"origin_latitude":-3.3869,"destination_longitude":36.825,"destination_latitude":-3.390,"radius_m":2000,"candidate_limit":10,"include_unverified_transfers":false}
```

Constraints: longitude −180..180, latitude −90..90, `radius_m` >0 and ≤5000, `candidate_limit` 1–50.

Success response:

```json
{
  "status":"success",
  "origin":{"longitude":36.8219,"latitude":-3.3869},
  "destination":{"longitude":36.825,"latitude":-3.39},
  "include_unverified_transfers":false,
  "ranking_method":"Walking time, then transfer count, then walking distance.",
  "total_journeys":1,
  "journeys":[{
    "boarding_stop":{"id":1,"name":"Clock Tower","is_verified":true},
    "alighting_stop":{"id":8,"name":"Njiro","is_verified":true},
    "access":{"mode":"walking","distance_m":350.0,"distance_provenance":"routed","duration_seconds":260,"duration_minutes":4.33,"geometry":"<encoded geometry>"},
    "transit":{"mode":"dala_dala","path":{},"instructions":{},"duration_seconds":null,"in_vehicle_duration_seconds":null,"waiting_duration_seconds":null,"duration_estimate_available":false,"fare_tzs":1200.0,"fare_breakdown":[],"fare_estimate_available":true},
    "transfer_walks":[{"transfer_id":10,"from_stop_id":5,"to_stop_id":6,"recorded_distance_m":150.0,"routed_distance_m":180.0,"effective_distance_m":180.0,"distance_provenance":"routed","duration_seconds":130,"geometry":"<encoded geometry>","routing_status":"success"}],
    "egress":{"mode":"walking","distance_m":500.0,"distance_provenance":"routed","duration_seconds":360,"duration_minutes":6.0,"geometry":"<encoded geometry>"},
    "metrics":{"access_walking_distance_m":350.0,"egress_walking_distance_m":500.0,"transfer_walking_distance_m":180.0,"total_walking_distance_m":1030.0,"total_walking_distance_provenance":"routed","transfer_count":1}
  }]
}
```

Actual geometry is whatever the Valhalla provider returns. `status` can also be `no_candidates` or `no_journey_found`; those responses contain a message and an empty `journeys` list. Unknown distance is `null`, never zero; provenance is `routed`, `recorded`, or `unknown`. Same-stop changes count as transfers and have known zero distance.

## System endpoints

- `GET /` — public. Returns `{"application":"FIKA","message":"Welcome to the FIKA API","version":"0.1.0"}`.
- `GET /health` — public. Returns status `healthy` and a UTC timestamp.
- `GET /health/db` — public. 200 returns database/PostGIS connectivity metadata; 503 returns `{"detail":"Database connection unavailable."}`.
- `GET /openapi.json`, `/docs`, `/redoc` — generated FastAPI documentation.

## Administrative/field endpoints

These are not required by the passenger MVP but are present:

- `POST /api/v1/journeys/observations` — field researcher/operator/admin bearer; submits a timezone-aware route observation.
- `POST/PATCH/DELETE /api/v1/routes...` and route-stop endpoints — operator/admin bearer.
- `POST/PATCH/DELETE /api/v1/transfers...` — operator/admin bearer.
- `POST/PATCH /api/v1/fares...` — operator/admin bearer; `POST /api/v1/fares/{fare_id}/verify` — admin bearer.
- `GET/PATCH /api/v1/auth/users...` and `/api/v1/auth/admin-check` — admin bearer.
- `GET /api/v1/admin/audit-logs` — admin bearer.

Management response shapes are the corresponding `RouteResponse`, `StopResponse`, `RouteStopResponse`, `TransferResponse`, `FareResponse`, `UserResponse`, or a small message object. The complete mounted management paths are:

- `POST /api/v1/routes`, `PATCH/DELETE /api/v1/routes/{route_id}` — operator/admin; route code 1–30 characters, name 2–150, optional path with at least two valid coordinate pairs.
- `POST /api/v1/routes/{route_id}/stops`, `PATCH/DELETE /api/v1/route-stops/{route_stop_id}` — operator/admin; positive stop/sequence IDs, sequence must remain within route order.
- `POST/PATCH/DELETE /api/v1/transfers`, `/api/v1/transfers/{transfer_id}` — operator/admin; routes must differ, endpoints must belong to their routes, walking distance is nullable but non-negative.
- `GET /api/v1/fares/routes/{route_id}/current` — public; 404 when no verified effective fare exists.
- `GET /api/v1/fares/routes/{route_id}` — operator/admin; fare history.
- `POST /api/v1/fares/`, `PATCH /api/v1/fares/{fare_id}` — operator/admin; positive TZS amount and timezone-aware effective dates; overlapping periods return 409.
- `POST /api/v1/fares/{fare_id}/verify` — admin; verifies a fare.
- `GET /api/v1/auth/admin-check`, `GET /api/v1/auth/users` — admin bearer.
- `PATCH /api/v1/auth/users/{user_id}/role`, `PATCH /api/v1/auth/users/{user_id}/status` — admin bearer.
- `GET /api/v1/admin/audit-logs` — admin bearer.

## Not implemented

Destination text geocoding/search, map tile/vector-tile endpoints, real-time vehicle positions, journey detail retrieval, refresh tokens, logout/revocation, push notifications, and a passenger endpoint that returns route stops with embedded stop geometry are not implemented.
