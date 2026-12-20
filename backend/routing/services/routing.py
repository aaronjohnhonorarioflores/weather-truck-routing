"""
Routing via OpenRouteService (free API key) with a graceful fallback to the
public OSRM demo server when no key is configured.

Getting 3 route options
-----------------------
ORS only returns native "alternative routes" for trips under ~100 km. For the
long interstate trips this app targets, we instead build alternatives by routing
through offset waypoints - a lateral detour either side of the straight line -
so the three routes traverse different geography, and therefore different
weather. That is exactly what makes them worth comparing here.

Each route is decoded into an ordered list of (lat, lon) points with cumulative
distance (miles) and cumulative travel time (seconds), so the caller can place
checkpoints at exact mileages and know the ETA there.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import requests
from django.conf import settings

from .http import USER_AGENT, get_with_retry

ORS_URL = "https://api.heigit.org/openrouteservice/v2/directions/driving-hgv/geojson"
OSRM_URL = "https://router.project-osrm.org/route/v1/driving"
METERS_PER_MILE = 1609.344
ORS_ALT_MAX_KM = 95  # ORS allows native alternatives only below ~100 km
# Lateral offsets (as a fraction of the straight-line length) tried either side
# to synthesise distinct alternatives for longer trips.
OFFSET_CANDIDATES = [(sign, frac) for frac in (0.14, 0.20, 0.10, 0.26) for sign in (-1, 1)]


class RoutingError(Exception):
    pass


@dataclass
class RoutePoint:
    lat: float
    lon: float
    cum_miles: float
    eta_offset_s: float  # seconds from departure to reach this point


@dataclass
class Route:
    label: str
    distance_miles: float
    duration_s: float
    points: list[RoutePoint] = field(default_factory=list)

    @property
    def geometry(self) -> list[list[float]]:
        return [[p.lat, p.lon] for p in self.points]


def _haversine_miles(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    dlat, dlon = lat2 - lat1, lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * 3958.7613 * math.asin(math.sqrt(h))


def _build_points(coords_lonlat: list[list[float]], total_duration_s: float) -> list[RoutePoint]:
    """Polyline ([lon, lat]) -> RoutePoints with cumulative miles and ETA.
    ETA is distributed proportionally to distance along the route."""
    cum = 0.0
    prev = None
    raw = []
    for lon, lat in coords_lonlat:
        if prev is not None:
            cum += _haversine_miles(prev, (lat, lon))
        raw.append((lat, lon, cum))
        prev = (lat, lon)
    total_miles = cum or 1.0
    return [
        RoutePoint(lat=lat, lon=lon, cum_miles=c, eta_offset_s=total_duration_s * (c / total_miles))
        for lat, lon, c in raw
    ]


def _offset_midpoint(o, d, sign, frac):
    """A point offset perpendicular to the o->d line at its midpoint."""
    mlat, mlon = (o[0] + d[0]) / 2, (o[1] + d[1]) / 2
    dlat, dlon = d[0] - o[0], d[1] - o[1]
    length = math.hypot(dlat, dlon) or 1.0
    return (mlat + (-dlon / length) * length * frac * sign, mlon + (dlat / length) * length * frac * sign)


def _ors_call(coords_lonlat, alternatives=False):
    """Return a list of (distance_miles, duration_s, coords_lonlat); [] on error
    (e.g. a waypoint with no routable road nearby returns 404)."""
    body = {"coordinates": coords_lonlat, "instructions": False, "radiuses": [-1] * len(coords_lonlat)}
    if alternatives:
        body["alternative_routes"] = {"target_count": 3, "share_factor": 0.6, "weight_factor": 1.8}
    resp = requests.post(
        ORS_URL,
        json=body,
        headers={"Authorization": settings.ORS_API_KEY, "Content-Type": "application/json", "User-Agent": USER_AGENT},
        timeout=40,
    )
    if resp.status_code != 200:
        return []
    out = []
    for feat in resp.json().get("features", []):
        s = feat["properties"]["summary"]
        out.append((s["distance"] / METERS_PER_MILE, s["duration"], feat["geometry"]["coordinates"]))
    return out


def _distinct(cand, kept) -> bool:
    """A candidate route is distinct if its length differs enough from all kept."""
    return all(abs(cand[0] - k[0]) > max(12.0, 0.03 * k[0]) for k in kept)


def _ors_routes(origin, destination) -> list[Route]:
    o, d = origin, destination
    straight_km = _haversine_miles(o, d) * 1.609344
    o_ll, d_ll = [o[1], o[0]], [d[1], d[0]]

    raw = _ors_call([o_ll, d_ll], alternatives=straight_km <= ORS_ALT_MAX_KM)
    if len(raw) < 3:
        kept = list(raw)
        if not kept:  # ensure we at least have the direct route
            kept = _ors_call([o_ll, d_ll])
        for sign, frac in OFFSET_CANDIDATES:
            if len(kept) >= 3:
                break
            via = _offset_midpoint(o, d, sign, frac)
            alt = _ors_call([o_ll, [via[1], via[0]], d_ll])
            if alt and _distinct(alt[0], kept):
                kept.append(alt[0])
        raw = kept

    # Shortest first, so "Route A" is the quickest option.
    raw.sort(key=lambda r: r[1])
    return [
        Route(
            label=f"Route {chr(65 + i)}",
            distance_miles=round(dist_mi, 1),
            duration_s=dur_s,
            points=_build_points(coords, dur_s),
        )
        for i, (dist_mi, dur_s, coords) in enumerate(raw[:3])
    ]


def _osrm_routes(origin, destination) -> list[Route]:
    """Fallback: OSRM demo server. Alternative count varies by road network."""
    coord = f"{origin[1]},{origin[0]};{destination[1]},{destination[0]}"
    resp = get_with_retry(
        f"{OSRM_URL}/{coord}",
        params={"alternatives": "3", "overview": "full", "geometries": "geojson"},
        timeout=30,
    )
    resp.raise_for_status()
    data = resp.json()
    if data.get("code") != "Ok":
        raise RoutingError(f"OSRM error: {data.get('message', data.get('code'))}")
    routes = []
    for i, r in enumerate(data["routes"][:3]):
        routes.append(
            Route(
                label=f"Route {chr(65 + i)}",
                distance_miles=round(r["distance"] / METERS_PER_MILE, 1),
                duration_s=r["duration"],
                points=_build_points(r["geometry"]["coordinates"], r["duration"]),
            )
        )
    return routes


def get_routes(origin: tuple[float, float], destination: tuple[float, float]) -> list[Route]:
    """Return up to 3 route options between origin and destination (lat, lon)."""
    routes: list[Route] = []
    if settings.ORS_API_KEY:
        try:
            routes = _ors_routes(origin, destination)
        except Exception:  # noqa: BLE001 - fall back to OSRM on any ORS failure
            routes = []
    if not routes:
        routes = _osrm_routes(origin, destination)
    if not routes:
        raise RoutingError("No routes found between the given locations.")
    return routes
