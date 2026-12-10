# FIKA Passenger Web MVP

This is a small, mobile-first passenger interface for validating the FIKA journey experience before Flutter.

## Run locally

```powershell
cd web
npm install
npm run dev
```

The API base URL defaults to the web app's current origin and can be changed in the interface. During Vite development, `/api`, `/health`, and `/openapi.json` are proxied to `http://127.0.0.1:8000`. The interface searches the existing stop catalogue by text, submits selected stop coordinates to `POST /api/v1/journeys/plan-coordinates`, preserves multiple alternatives, and lets the passenger select which alternative controls the map and stop markers. It can include unverified transfer links for data review. MapLibre renders walking geometry returned by Valhalla and the route geometry returned by the selected route records.

The backend must allow the web origin through CORS for browser requests from the Vite development server. This frontend does not duplicate routing logic or alter the backend schema.
