# FIKA Passenger Web MVP Audit

Date: 2026-12-08

This audit records the current repository state against the passenger-web and data-acquisition brief. It distinguishes implemented behavior from assumptions and from work that still requires real transport data or device validation.

## Baseline

- Backend: FastAPI application with the existing route/stop/transfer graph and coordinate journey planner.
- Frontend: Vite plus vanilla ES modules in `web/`; MapLibre GL JS is loaded from the browser CDN. There is no React or frontend test runner.
- Backend test collection: 190 tests collected successfully.
- Backend full test run: 198 passed and 2 warnings.
- Frontend production build: passed with `npm.cmd run build`.
- Current repository data is synthetic pilot data: 3 active stops, 2 routes and 1 transfer. It is not a verified Arusha transport dataset.

## Working now

### Passenger planning

- Stop-name search is available against `GET /api/v1/stops`.
- The default planner calls the existing `POST /api/v1/journeys/plan-coordinates` endpoint, preserving access/egress walking and ranked alternatives.
- Advanced/testing coordinate entry remains available and is sent to the same coordinate planner.
- The UI can request unverified transfers explicitly; the default remains to exclude them.
- Journey cards show available travel time, fare, walking distance, transfer count, route badges and expandable instructions. Missing values are labelled unavailable rather than invented.

### Map

- The map is the primary results surface and shows origin/destination markers.
- Walking geometry is drawn when the planner returns Valhalla geometry.
- Exact coordinates that match a mapped stop can still be planned if Valhalla is unavailable; the API reports zero walking distance and no geometry for that leg rather than inventing a street path.
- Transit lines are drawn from the existing route `path` geometry.
- Boarding, alighting and transfer stop markers are added when those stops can be retrieved.
- Recorded transfers without geometry are not given fabricated lines; only their recorded distance/provenance can be shown.

### Location

- The browser `navigator.geolocation` flow can find the nearest mapped stop and populate the origin field.
- Manual stop selection and advanced coordinates provide fallback paths.
- No claim is made that GPS has been validated on a physical smartphone or under HTTPS.

## Gaps and risks

- Place search is not geocoding. It searches the mapped stop catalogue only; arbitrary addresses and landmarks are not yet resolved to coordinates.
- Alternatives are displayed and selecting an alternative updates the selected card, map geometry and stop markers.
- There is no frontend automated test suite; only the production build has been validated.
- Browser UI automation and physical-device GPS validation have not been completed, so browser permission behavior, accuracy messaging, retry behavior and HTTPS deployment remain unverified.
- The map provider is now configurable through `VITE_MAP_STYLE_URL` and `VITE_MAP_ATTRIBUTION`, with visible attribution controls. A production provider still needs to be selected and its usage policy validated.
- Route colors are a deterministic frontend palette, not verified operator-provided route metadata.
- The live database contains synthetic test records, including an unverified transfer. It must not be presented as published passenger data.

## Data-acquisition readiness

The backend already has role-based route/stop operations, unverified records, journey observations and audit logging. An acquisition submission/review workflow is now present through `/api/v1/acquisition`, with provenance fields, role restrictions, review decisions and immutable verification events. It is deliberately separate from passenger publication.

Remaining acquisition gaps include:

- source, collector, capture time, accuracy and provenance metadata on stop/route/transfer geometry;
- GPS trace or observation storage suitable for a smartphone survey;
- correction/version replacement and a publication adapter into official route/stop/transfer records;
- verification history and publish snapshots;
- duplicate/suspicious-record detection beyond name/code conflict checks;
- a device-tested GPS acquisition client; the collector now supports browser `watchPosition` recording but has not been exercised on a physical smartphone.

The existing `JourneyObservation` model records journey timing observations, but it is not a substitute for a GPS survey or geometry-provenance record.

## Recommended next implementation order

1. Add selected-alternative state so the chosen journey drives cards, markers and geometry together.
2. Add a production map style/provider and visible attribution.
3. Define acquisition and verification schemas before building a collector UI; preserve unverified state by default.
4. Build manual map acquisition for stops, route paths and transfers with source metadata.
5. Build smartphone GPS capture with accuracy and permission states, then validate on a real device.
6. Add frontend tests and end-to-end tests covering direct, alternative and transfer journeys.

## Evidence locations

- Frontend: `web/src/main.js`, `web/src/styles.css`, `web/index.html`
- Backend: `backend/app/`, `backend/tests/`, `backend/migrations/`
- Existing backend audit: `docs/backend_audit.md`
- Project brief supplied for this work: `C:\Users\Miso\.codex\attachments\b5e247df-62b9-4603-b492-45f873e9efda\pasted-text.txt`
