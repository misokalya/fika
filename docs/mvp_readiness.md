# FIKA Passenger MVP Readiness

Assessment based on the current backend implementation and the final audit.

| Step | Status | Assessment |
|---|---|---|
| 1. User opens FIKA | READY WITH LIMITATIONS | Backend root/health endpoints exist; deployment URL and app shell are outside this backend task. |
| 2. User grants location permission | READY WITH LIMITATIONS | A Flutter concern; the backend accepts coordinates, but does not obtain device permission or location. |
| 3. App obtains current location | READY WITH LIMITATIONS | The backend accepts longitude/latitude, but Flutter must provide the device location. |
| 4. User enters a destination | NOT READY | There is no destination search/geocoding endpoint. Flutter must supply coordinates from its own provider or a future approved backend capability. |
| 5. Backend returns daladala journeys | READY WITH LIMITATIONS | Both journey endpoints resolve physical stops through route-state membership; coordinate planning returns alternatives when Valhalla and database data are available. |
| 6. App displays alternatives on a map | READY WITH LIMITATIONS | Journey responses include stop IDs, coordinates indirectly through discovery, and walking geometry, but there is no backend map-tile endpoint. Flutter must use a map SDK and join discovery data. |
| 7. User selects a journey | READY WITH LIMITATIONS | The coordinate response contains journey alternatives, but there is no separate journey-ID/detail endpoint; selection must use the returned object in memory. |
| 8. App displays boarding instructions | READY WITH LIMITATIONS | Ride instructions and route metadata are returned for both stop-ID and coordinate planning. |
| 9. User follows ride/transfer instructions | READY WITH LIMITATIONS | Same-stop route changes and explicit walking transfers are represented and counted. Real-time vehicle tracking and progress updates are not implemented. |
| 10. App displays walking directions to next stop | READY WITH LIMITATIONS | Valhalla geometry/distance may be returned for access, egress, and routed transfers. Service failure can leave distance/duration unavailable. |
| 11. App displays final destination and fare | READY WITH LIMITATIONS | Egress geometry is returned and fare estimates are returned when every route leg has a verified effective fare. No live fare guarantee exists. |

## Blockers before a confident MVP handoff

1. Provide a destination search/geocoding strategy. This can be external Flutter functionality, but it is not supplied by FIKA.
2. Operate and monitor Valhalla with a documented reachable URL, timeout, and availability expectation.
3. Decide whether the mobile app will load and cache stop/route data or whether a future API should embed route-stop geometry.
4. Define production token lifecycle policy; current JWTs have no refresh or revocation endpoint.

## Overall classification

**READY WITH LIMITATIONS for Flutter API integration; NOT READY for an end-to-end passenger MVP without the blockers above.**

No Flutter code was created, and no Phase 2 implementation was started.
