"""
Routing via OpenRouteService (free API key required) with a graceful
fallback to the public OSRM demo server when no key is configured.

Responsibilities
----------------
1. Fetch up to 3 route options between two coordinates.
2. Decode each route into an ordered list of (lat, lon) points with
   cumulative distance (miles) and cumulative travel time (seconds), so the
   caller can place checkpoints at exact mileages and know the ETA there.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import requests
from django.conf import settings

from .http import USER_AGENT

ORS_URL = "https://api.openrouteservice.org/v2/directions/driving-hgv/geojson"
OSRM_URL = "https://router.project-osrm.org/route/v1/driving"
METERS_PER_MILE = 1609.344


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
        """[[lat, lon], ...] for drawing on a map."""
        return [[p.lat, p.lon] for p in self.points]


def _haversine_miles(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    dlat, dlon = lat2 - lat1, lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * 3958.7613 * math.asin(math.sqrt(h))


def _build_points(coords_lonlat: list[list[float]], total_duration_s: float) -> list[RoutePoint]:
    """
    Turn a polyline (list of [lon, lat]) into RoutePoints. Cumulative distance
    is computed geodesically; ETA is distributed proportionally to distance
    (a reasonable approximation when per-step timings aren't available).
    """
    pts: list[RoutePoint] = []
    cum = 0.0
    prev: tuple[float, float] | None = None
    # First pass: cumulative miles.
    raw = []
    for lon, lat in coords_lonlat:
        if prev is not None:
            cum += _haversine_miles(prev, (lat, lon))
        raw.append((lat, lon, cum))
        prev = (lat, lon)
    total_miles = cum or 1.0
    for lat, lon, c in raw:
        eta = total_duration_s * (c / total_miles)
        pts.append(RoutePoint(lat=lat, lon=lon, cum_miles=c, eta_offset_s=eta))
    return pts


def _ors_routes(origin, destination) -> list[Route]:
    body = {
        "coordinates": [[origin[1], origin[0]], [destination[1], destination[0]]],
        "alternative_routes": {"target_count": 3, "share_factor": 0.6, "weight_factor": 1.8},
        "instructions": False,
    }
    resp = requests.post(
        ORS_URL,
        json=body,
        headers={
            "Authorization": settings.ORS_API_KEY,
            "Content-Type": "application/json",
            "User-Agent": USER_AGENT,
        },
        timeout=30,
    )
    resp.raise_for_status()
    data = resp.json()
    routes: list[Route] = []
    for i, feat in enumerate(data.get("features", [])):
        summary = feat["properties"]["summary"]
        coords = feat["geometry"]["coordinates"]
        dist_miles = summary["distance"] / METERS_PER_MILE
        dur_s = summary["duration"]
        routes.append(
            Route(
                label=f"Route {chr(65 + i)}",
                distance_miles=round(dist_miles, 1),
                duration_s=dur_s,
                points=_build_points(coords, dur_s),
            )
        )
    return routes


def _osrm_routes(origin, destination) -> list[Route]:
    """Fallback: OSRM demo server. Returns alternatives when available."""
    coord = f"{origin[1]},{origin[0]};{destination[1]},{destination[0]}"
    resp = requests.get(
        f"{OSRM_URL}/{coord}",
        params={"alternatives": "3", "overview": "full", "geometries": "geojson"},
        headers={"User-Agent": USER_AGENT},
        timeout=30,
    )
    resp.raise_for_status()
    data = resp.json()
    if data.get("code") != "Ok":
        raise RoutingError(f"OSRM error: {data.get('message', data.get('code'))}")
    routes: list[Route] = []
    for i, r in enumerate(data["routes"][:3]):
        coords = r["geometry"]["coordinates"]
        dist_miles = r["distance"] / METERS_PER_MILE
        dur_s = r["duration"]
        routes.append(
            Route(
                label=f"Route {chr(65 + i)}",
                distance_miles=round(dist_miles, 1),
                duration_s=dur_s,
                points=_build_points(coords, dur_s),
            )
        )
    return routes


def get_routes(origin: tuple[float, float], destination: tuple[float, float]) -> list[Route]:
    """Return up to 3 route options between origin and destination (lat, lon)."""
    if settings.ORS_API_KEY:
        routes = _ors_routes(origin, destination)
    else:
        routes = _osrm_routes(origin, destination)
    if not routes:
        raise RoutingError("No routes found between the given locations.")
    return routes
