# FIKA Web MVP Validation

Status: in progress (2026-12-08)

The complete backend suite currently passes: 198 tests passed with 2 deprecation warnings.

The frontend unit suite (`npm test`) currently has 4 passing tests covering coordinate distance, route-polyline decoding and GPS survey summaries.

## Verified

| Capability | Evidence | Result |
|---|---|---|
| Passenger web bundle | `web` `npm.cmd run build` | Pass |
| Frontend unit suite | `web` `npm.cmd test` | 3 passed |
| Backend test inventory | `pytest --collect-only -q` | 198 collected |
| Stop-name search | `web/src/main.js` calls public stops endpoint | Implemented |
| Coordinate fallback | Advanced fields call `plan-coordinates` | Implemented |
| Multiple alternatives | Coordinate planner response is rendered as cards | Implemented |
| Alternative selection | Selected card drives map geometry and markers | Implemented and build-verified |
| Route/stop map display | MapLibre lines and markers are created from API geometry | Implemented; browser visual validation pending |
| GPS start | `navigator.geolocation` preserves actual coordinates, reports accuracy and uses nearest mapped stop as fallback context | Implemented; device validation pending |
| Exact mapped-coordinate planning without Valhalla | Live API plan between seeded stop coordinates | Pass; returns 2 alternatives with walking geometry unavailable rather than fabricated |

## Required runtime checks

Run the API and web dev server, then validate with the current seeded records:

1. Plan Stop A to Stop B and confirm a direct route card and transit line.
2. Request at least two coordinate alternatives and select each card; confirm the map changes with the selection.
3. Enable unverified transfers and plan Stop A to the transfer stop; confirm the transfer card and transfer marker.
4. Deny GPS permission and confirm the manual stop fallback remains usable.
5. Run the same GPS flow on an HTTPS-capable smartphone; record accuracy and permission behavior.

Synthetic records must remain labelled as test data and must not be published as verified service data.

## Acquisition API smoke validation

The backend test `backend/tests/test_acquisition_api.py` verifies that a field researcher can submit a stop candidate, an operator can correct and review it as verified, a verification event is recorded, the candidate can be published into the official stop table with a publication event, and a passenger is denied submission access. It also verifies unverified candidates cannot be published.

The collector page build also verifies the static acquisition surface, but map-click behavior and GPS accuracy still require browser/device execution.

The collector implementation now includes optional `watchPosition` recording with timestamp, accuracy, duplicate filtering and permission/error handling. This is code-level evidence only until exercised on a physical device.

The reviewer surface is also code/build verified: it loads pending submissions, displays source and GPS accuracy, edits payload JSON, and exposes verify, reject and publish actions. Full visual interaction and physical GPS tests remain external validation tasks.

## Live HTTP smoke check

With the API and Vite servers running, `/health`, `/`, and `/acquisition.html` returned HTTP 200. The coordinate planner returned `success` with 2 alternatives for the seeded stop coordinates. The direct stop planner and unverified-transfer planner also returned successful responses. The exact-stop fallback reported no walking geometry, as required when no street route was available.

## Brief test matrix

| Test | Evidence | Status |
|---|---|---|
| 1. Plan a journey | Live `POST /journeys/plan` Stop 2 to Stop 3 | Pass |
| 2. Multiple alternatives | Live coordinate planner returned 2 alternatives | Pass |
| 3. Transfer journey | Live unverified-transfer plan returned 2 connections | Pass |
| 4. Actual map geometry | Route geometry is sourced from route records; Valhalla geometry is used when returned | Code/API pass; browser visual check pending |
| 5. GPS location | Browser geolocation implementation preserves coordinates and accuracy | Code pass; physical-device check pending |
| 6. Manual acquisition | Collector page, map capture code, draft/submit API, acquisition API and publication tests | Code/API pass; browser interaction pending |
| 7. GPS acquisition | Timestamped trace, accuracy, duplicate filtering and error handling implemented | Code pass; physical-device check pending |
| 8. Verification/publication | Review, correction, verification, publication validation and publication history tested | API pass; reviewer UI interaction pending |
| 9. Data integrity | Full backend suite plus publication relationship/geometry/duplicate checks | Pass within automated coverage |
| 10. Regression | 198 backend tests, 4 frontend tests, Alembic upgrade to `c3d9e7a1b6f0`, API smoke checks and `git diff --check` | Pass |

## Implementation report

1. **Already working:** FastAPI authentication, route/stop/transfer graph, stop-based planning, fares, walking integration and audit logging.
2. **Implemented:** Passenger Vite web app, stop-name search, advanced coordinates, alternatives, synchronized map selection, route/stop/transfer visualization, GPS-origin handling, manual acquisition, GPS trace capture, drafts, review and publication.
3. **Fixed:** Exact mapped-stop planning no longer fails solely because Valhalla is unavailable; it reports zero walking distance with no fabricated geometry. CORS, publication validation, duplicate detection and frontend test coverage were added.
4. **Passed tests:** 198 backend tests, 4 frontend unit tests, production frontend build, live API smoke checks and `git diff --check`.
5. **Failed tests:** None in the current automated suite.
6. **Could not perform:** Browser visual interaction, browser permission-denial flow and physical-smartphone GPS testing because no browser/device surface was available.
7. **Arusha data availability:** The current database still contains synthetic pilot records, not a verified passenger-ready Arusha dataset.
8. **Map geometry:** Transit geometry comes from stored route paths; walking geometry comes from the routing provider when available. Missing geometry remains unavailable.
9. **Physical GPS:** Not verified on a smartphone; browser `watchPosition` and error/fallback handling are implemented.
10. **Remaining blockers:** Select and approve a production tile provider/attribution, validate the UI in a browser, run the GPS workflow on HTTPS hardware, and replace synthetic records with reviewed transport data.
