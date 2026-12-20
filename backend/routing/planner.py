"""
Trip planner: orchestrates geocoding, routing, checkpoint sampling, weather
sampling, risk classification, and route recommendation.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from . import risk
from .services import geocode, routing, weather


def _place_checkpoints(route: routing.Route, interval_miles: float) -> list[dict]:
    """
    Walk the route polyline and emit a checkpoint every ``interval_miles``,
    always including origin (mile 0) and destination. Each checkpoint carries
    the ETA offset and the ``segment_miles`` of road it represents (used for
    distance-weighted risk scoring).
    """
    pts = route.points
    if not pts:
        return []
    targets = []
    m = 0.0
    while m < route.distance_miles:
        targets.append(m)
        m += interval_miles
    targets.append(route.distance_miles)  # ensure destination

    checkpoints = []
    j = 0
    for t in targets:
        # Advance to the first polyline point at/after the target mileage.
        while j < len(pts) - 1 and pts[j].cum_miles < t:
            j += 1
        p = pts[j]
        checkpoints.append(
            {"lat": p.lat, "lon": p.lon, "cum_miles": round(p.cum_miles, 2), "eta_offset_s": p.eta_offset_s}
        )
    # segment_miles = distance to the next checkpoint (last one gets 0).
    for i, c in enumerate(checkpoints):
        nxt = checkpoints[i + 1]["cum_miles"] if i + 1 < len(checkpoints) else c["cum_miles"]
        c["segment_miles"] = round(max(nxt - c["cum_miles"], 0.0), 2)
    return checkpoints


def plan_trip(
    *,
    origin: str,
    destination: str,
    departure: datetime,
    load_lb: float,
    interval_miles: float = 25.0,
) -> dict:
    o = geocode.geocode(origin)
    d = geocode.geocode(destination)
    routes = routing.get_routes(o, d)

    result_routes = []
    for route in routes:
        checkpoints = _place_checkpoints(route, interval_miles)
        forecasts = weather.get_forecasts([(c["lat"], c["lon"]) for c in checkpoints])

        for c, fc in zip(checkpoints, forecasts):
            eta = departure + timedelta(seconds=c["eta_offset_s"])
            idx = fc.index_for(eta)
            sample = fc.sample(idx)
            cr = risk.classify_checkpoint(
                wind_mph=sample["wind_mph"],
                rain_in_hr=sample["rain_in_hr"],
                snow_in_hr=sample["snow_in_hr"],
                load_lb=load_lb,
            )
            c["eta"] = eta.isoformat()
            c["weather"] = sample
            c["risk_level"] = cr.level
            c["risk_name"] = cr.name
            c["risk_driver"] = cr.driver()
            # Full 0-48h series for the client-side heatmap slider.
            c["forecast_series"] = fc.series()

        score = risk.score_route(checkpoints, route.duration_s)
        result_routes.append(
            {
                "label": route.label,
                "distance_miles": route.distance_miles,
                "duration_s": round(route.duration_s),
                "duration_hr": round(route.duration_s / 3600, 2),
                "geometry": route.geometry,
                "checkpoints": checkpoints,
                "score": {
                    "no_travel_miles": score.no_travel_miles,
                    "severe_miles": score.severe_miles,
                    "high_miles": score.high_miles,
                    "avg_risk": score.avg_risk,
                },
            }
        )

    # Rank per the spec and flag the winner.
    ranked = sorted(
        range(len(result_routes)),
        key=lambda i: risk.RouteScore(
            no_travel_miles=result_routes[i]["score"]["no_travel_miles"],
            severe_miles=result_routes[i]["score"]["severe_miles"],
            high_miles=result_routes[i]["score"]["high_miles"],
            avg_risk=result_routes[i]["score"]["avg_risk"],
            duration_s=result_routes[i]["duration_s"],
        ).sort_key(),
    )
    recommended_index = ranked[0]
    for rank, i in enumerate(ranked):
        result_routes[i]["rank"] = rank + 1
        result_routes[i]["recommended"] = i == recommended_index

    return {
        "origin": {"query": origin, "lat": o[0], "lon": o[1]},
        "destination": {"query": destination, "lat": d[0], "lon": d[1]},
        "departure": departure.isoformat(),
        "load_lb": load_lb,
        "interval_miles": interval_miles,
        "recommended_index": recommended_index,
        "routes": result_routes,
    }
