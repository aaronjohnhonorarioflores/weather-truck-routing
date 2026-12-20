# Weather-Aware Truck Routing

A React + Django web app that helps a truck driver choose the **safest** route
based on weather, load weight, and travel time. The user enters an origin,
destination, departure time, and load weight; the app generates up to three
route options, samples the weather at checkpoints **at the truck's estimated
arrival time**, classifies risk using the Spotter rules, and recommends the
safest route. It draws every route, its checkpoints, and a 0–48h weather
heatmap on a map.

---

## Architecture

```
frontend (React + Vite + Leaflet)
   │  POST /api/plan/
   ▼
backend (Django + DRF)  ── planner.py orchestrates:
   ├─ services/geocode.py   Nominatim        (origin/destination → lat,lon)
   ├─ services/routing.py   OpenRouteService (3 route alternatives; OSRM fallback)
   ├─ services/weather.py   Open-Meteo       (batch 0–48h hourly forecast)
   └─ risk.py               pure risk engine (classification + recommendation)
```

### Why these pieces

- **`risk.py` is pure and fully unit-tested** (`backend/routing/tests.py`, 11
  tests covering every threshold boundary and load rule). Correctness is the
  highest-weighted criterion, so the scoring logic has zero I/O and a truth
  table.
- **ETA-aware weather.** Each checkpoint's arrival time is computed from the
  route's cumulative distance/duration, and the weather is read from the hour
  nearest that arrival — not "now".
- **One weather call per route.** Open-Meteo accepts many coordinates per
  request, so every checkpoint on a route is fetched in a single call, and the
  **full 0–48h series is returned**. The forecast slider then re-renders the
  heatmap instantly, with no refetch.
- **Distance-weighted scoring.** Each checkpoint owns the stretch of road to the
  next one (`segment_miles`), so Severe/High "miles" and average risk reflect
  distance, not checkpoint count.

### Recommendation logic (per spec)

Routes are ranked by: (1) any **No-Travel** miles pushes a route to the bottom,
then (2) fewest **Severe** miles → (3) fewest **High** miles → (4) lowest
average risk → (5) shortest travel time. See `RouteScore.sort_key`.

### Risk + load rules

Implemented exactly as specified in `risk.py` (`wind_risk`, `rain_risk`,
`snow_risk`, `load_adjustment`). The overall checkpoint risk is the **max** of
the three weather conditions and the load-imposed floor.

---

## Running locally

### Backend

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # optional: add ORS_API_KEY for 3 real routes
python manage.py test         # 11 tests, all pass
python manage.py runserver    # http://localhost:8000
```

### Frontend

```bash
cd frontend
cp .env.example .env          # VITE_API_BASE=http://localhost:8000
npm install
npm run dev                   # http://localhost:5173
```

---

## API keys

| Service          | Key needed? | Notes                                                        |
| ---------------- | ----------- | ------------------------------------------------------------ |
| Nominatim (geo)  | No          | Free, keyless.                                               |
| Open-Meteo (wx)  | No          | Free, keyless. Units requested in mph / inch / °F.           |
| OpenRouteService | **Free key**| Set `ORS_API_KEY` for reliable **3 alternative routes**.     |
| OSRM (fallback)  | No          | Used when `ORS_API_KEY` is empty; alternative count varies.  |

> Get a free ORS key at https://openrouteservice.org/dev/#/signup. Without it the
> app still runs via OSRM, but the public OSRM demo server returns fewer
> alternatives on corridors with only one real highway.

---

## Deployment

`render.yaml` deploys the backend (gunicorn web service) and frontend (static
site) to Render in one click. Set `ORS_API_KEY` in the dashboard and point
`VITE_API_BASE` at the deployed API URL. Any static host (Vercel/Netlify) works
for the frontend; any WSGI host (Render/Railway/Fly) works for the backend.

---

## Trade-offs & notes

- No database — the app is stateless; every plan is computed on demand. SQLite
  in-memory is configured only to satisfy Django's app registry.
- ETA within a route is distributed proportionally to distance. With an ORS key
  this is close; a future improvement is per-step timing for curvier routes.
- The heatmap intensity mirrors the backend thresholds in `frontend/src/lib/risk.js`;
  both derive from the same spec table.
