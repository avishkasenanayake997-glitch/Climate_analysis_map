# Impact map

Click the map or search for a place to check its climate risks. This is a standalone project: no login, no database, no API keys.

## Run it

You need Node.js 20.11+ and Python 3.11+.

```
npm run setup     # first time only
npm run dev
```

Open http://localhost:3200. Press Ctrl+C to stop.

## What's inside

- `frontend/` is the page (Next.js, Tailwind, Leaflet), on port 3200.
- `backend/` is the climate API (FastAPI), on port 4200. It accepts connections from this computer only.
- `backend/app/services/report_builder.py` holds the hazard calculations and rating thresholds.

If the backend runs somewhere else, set `BACKEND_URL` in `frontend/.env.local`.

## Data sources

Open-Meteo (climate, elevation, river flow, place search), the USGS earthquake catalog, and OpenStreetMap tiles. All need an internet connection. Check each provider's usage terms before commercial or high-traffic use.

## Tests

```
cd backend
.venv\Scripts\python -m pytest
```
