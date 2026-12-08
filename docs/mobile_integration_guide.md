# FIKA Mobile Integration Guide

## Base URL configuration

Do not hardcode `localhost` in the Flutter app. Use a build-time or environment configuration such as `FIKA_API_BASE_URL`.

- Android emulator to a backend on the host machine: `http://10.0.2.2:<port>`.
- iOS simulator to a backend on the host machine: `http://127.0.0.1:<port>`.
- Physical device: `http://<developer-machine-LAN-IP>:<port>` with the backend bound to an accessible interface and firewall/network access enabled.
- Production: use the deployed HTTPS API origin, for example `https://api.example.tld`.

The backend currently has no versioned deployment host in the repository, so the app must receive the actual base URL from deployment configuration.

## Authentication

1. Register or log in through `/api/v1/auth/...`.
2. Store the short-lived access token in platform secure storage (Android Keystore-backed storage/iOS Keychain), not plain preferences or logs.
3. Send `Authorization: Bearer <token>` on protected requests.
4. On 401, clear the token and return the user to login. There is no refresh endpoint.
5. On logout, delete the token locally; server-side logout/revocation is not implemented.

## Recommended request handling

Use a single API client with:

- a configured base URL and connect/receive timeout;
- JSON decoding with nullable fields preserved;
- explicit handling for 401, 403, 404, 409, 422, 500, and 503;
- a parser that accepts both string and list forms of `detail`;
- request IDs/client logs that exclude tokens, passwords, and database data.

For journey planning, show a loading state while access, egress, transfer, and transit calculations run. A Valhalla failure may produce `no_candidates` or a no-journey result rather than a partial route.

## Discovery and pagination

Stops, routes, and transfers use offset pagination. `skip` starts at 0 and `limit` is at most 500. There are no cursors. `active_only=true` is the default for routes and stops; `verified_only=false` is the default for stops and transfers.

For a map, load stops and routes separately. Route-stop records provide ordered IDs and sequence, but not embedded coordinates. Avoid issuing one request per route-stop in large networks; cache stop records locally for the session.

## Coordinates, units, and nullability

- API coordinate order in route paths is `[longitude, latitude]`; journey request fields are explicit longitude/latitude fields.
- Use `double`/`num` in Dart for coordinates and distances.
- `_m` means metres; `_km` means kilometres; `_seconds` and `_minutes` are numeric durations.
- `walking_distance_m` may be `null`. Never treat null as zero.
- Distance provenance is exactly `routed`, `recorded`, or `unknown`.
- Same-stop route changes have zero walking distance and count as one transfer.
- Fare values are Tanzanian shillings (`fare_tzs`) and may be null when a verified fare is unavailable.
- Transit duration values may be null when verified observations are unavailable.

## Journey UI strategy

Use `POST /api/v1/journeys/plan-coordinates` for the MVP because it accepts the user's location and destination coordinates and returns alternatives. Render:

- `boarding_stop` and `alighting_stop` markers;
- `access` and `egress` walking geometry when present;
- each ride instruction grouped by route;
- each `transfer_walks` item and same-stop transfer instruction;
- `metrics.transfer_count`, walking distances, and provenance;
- fare only when `fare_estimate_available=true`.

The stop-ID planner endpoint now resolves physical IDs through route-state membership and is available when the app already has selected stop IDs. The coordinate endpoint remains the preferred primary path when planning directly from device coordinates.

## Error, empty, and degraded states

- 401: clear token/re-authenticate for protected endpoints.
- 403: show that the account lacks the required role; passenger users should not call admin endpoints.
- 404: show unavailable stop/route/journey state.
- 409: show duplicate/conflict feedback for management workflows.
- 422: show field-level validation errors; preserve the server message where useful.
- 503: show temporary service-unavailable UI and allow retry; do not display raw server exception text.
- `no_candidates`: no routable nearby access/egress candidates.
- `no_journey_found`: nearby stops exist but no connected dala-dala journey was found.
- `fare_estimate_available=false`: display “fare unavailable” rather than zero.
- unknown walking distance: display “distance unavailable” rather than an estimate of zero.

## Network and security notes

Use HTTPS outside local development. Do not log access tokens or full request bodies containing credentials. Do not assume the JWT role claim alone grants access; the server checks the current database user and role.
