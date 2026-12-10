# FIKA Data Verification Workflow

## Status model

`draft -> submitted -> under_review -> verified` or `rejected` / `superseded`.

Only verified, active records should be exposed through the default passenger dataset. Unverified transfers may be included only through the existing explicit planner option and must be labelled as estimates.

## Reviewer checklist

- confirm source and collection metadata;
- inspect stop and route geometry on the map;
- check route-stop ordering and route membership;
- check transfer endpoints, distance and direction;
- compare duplicates and prior versions;
- record the decision, reviewer and reason in an immutable verification event.

The backend now stores acquisition submissions, review status, reviewer metadata, audit logs and immutable verification events. Collectors can save a `draft` and explicitly transition it to `pending`; pending submissions are then reviewed. The `/acquisition.html` reviewer surface displays source and GPS accuracy, focuses the map on submitted geometry, allows JSON metadata correction, and supports verify/reject/publish actions. Authorized reviewers can publish verified stop, route and transfer candidates through `/api/v1/acquisition/submissions/{id}/publish`; publication validates payloads, route-stop relationships, geometry, duplicate route codes and duplicate stop names/locations, writes official records, and records a publication event.
