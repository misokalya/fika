# FIKA Passenger Web MVP Setup

## Backend

From `backend/`:

```powershell
& '.\.venv\Scripts\python.exe' -m pytest -q
uvicorn app.main:app --reload
```

The API must be reachable before opening the web app. The current test database contains synthetic pilot records.

For a separately hosted web build, set `FIKA_ALLOWED_ORIGINS` in the backend environment to a comma-separated allowlist containing the exact HTTPS web origin. The development defaults allow only the two local Vite origins.

## Web app

From `web/`:

```powershell
npm install
npm run dev
```

The app searches mapped stops by name. Coordinate entry is under “Advanced and testing options”. The API base URL can be changed in the planner for local or separately hosted APIs.

The collector page is available at `/acquisition.html`. It requires a bearer token for a field researcher, operator or administrator and submits candidates to `/api/v1/acquisition/submissions`. Never paste a token into a shared or public browser session.

The development default is the OSM-based OpenFreeMap Liberty vector style (`https://tiles.openfreemap.org/styles/liberty`) with `OpenFreeMap © OpenMapTiles Data from OpenStreetMap` attribution. OpenFreeMap is a public, as-is service with no SLA; use it for development and validation, and select/approve a production provider or self-hosted service before deployment. Copy `web/.env.example` to a local environment file to configure a different style and its exact attribution.

## Production caveats

Do not use the public OpenFreeMap instance as an assumed production dependency without reviewing its terms, availability and operational needs. Browser GPS requires a secure context in normal browsers; validate on a real device before claiming field readiness.
