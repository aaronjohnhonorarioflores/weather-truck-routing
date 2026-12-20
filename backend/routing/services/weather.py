"""
Weather forecasts (keyless).

Primary: Open-Meteo - accepts many coordinates in one request and returns clean
hourly wind/rain/snow, ideal when reachable.

Fallback: MET Norway (api.met.no) - used when Open-Meteo is unreachable or rate-
limited, which is the case from many shared cloud IPs (Open-Meteo returns 429
for datacenter ranges). MET Norway does not block datacenter IPs. It is queried
one point at a time and normalised into the same shape as the Open-Meteo result.

Both paths produce ``PointForecast`` objects: the arrival-hour slice drives risk
classification; the full 0-48h series powers the forecast-slider heatmap.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from functools import lru_cache

from .http import get_with_retry

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
MET_URL = "https://api.met.no/weatherapi/locationforecast/2.0/compact"
# MET Norway's terms ask for an identifying, non-default User-Agent.
MET_USER_AGENT = "WeatherAwareTruckRouting/1.0"
FORECAST_HOURS = 49  # 0..48 inclusive

HOURLY_VARS = ["wind_speed_10m", "precipitation", "rain", "snowfall", "temperature_2m", "weather_code"]

log = logging.getLogger(__name__)


class WeatherError(Exception):
    pass


class PointForecast:
    """Full hourly forecast for a single coordinate, in Open-Meteo's shape."""

    def __init__(self, times: list[str], hourly: dict):
        # ``times`` are ISO8601 UTC strings on the hour (no offset).
        self.epochs = [
            datetime.fromisoformat(t).replace(tzinfo=timezone.utc).timestamp() for t in times
        ]
        self.times = times
        self.wind = hourly.get("wind_speed_10m") or []
        self.rain = hourly.get("rain") or []
        self.snow = hourly.get("snowfall") or []
        self.precip = hourly.get("precipitation") or []
        self.temp = hourly.get("temperature_2m") or []
        self.code = hourly.get("weather_code") or []

    def index_for(self, when: datetime) -> int:
        target = when.timestamp()
        best_i, best_d = 0, float("inf")
        for i, e in enumerate(self.epochs):
            d = abs(e - target)
            if d < best_d:
                best_i, best_d = i, d
        return best_i

    def sample(self, idx: int) -> dict:
        def g(arr):
            return arr[idx] if idx < len(arr) else 0.0
        return {
            "wind_mph": g(self.wind),
            "rain_in_hr": g(self.rain),
            "snow_in_hr": g(self.snow),
            "precip_in_hr": g(self.precip),
            "temp_f": g(self.temp),
            "weather_code": int(g(self.code)),
            "time": self.times[idx] if idx < len(self.times) else None,
        }

    def series(self) -> list[dict]:
        return [self.sample(i) for i in range(min(FORECAST_HOURS, len(self.epochs)))]


def _open_meteo_batch(points: list[tuple[float, float]]) -> list[PointForecast]:
    lats = ",".join(f"{lat:.4f}" for lat, _ in points)
    lons = ",".join(f"{lon:.4f}" for _, lon in points)
    resp = get_with_retry(
        OPEN_METEO_URL,
        params={
            "latitude": lats,
            "longitude": lons,
            "hourly": ",".join(HOURLY_VARS),
            "wind_speed_unit": "mph",
            "precipitation_unit": "inch",
            "temperature_unit": "fahrenheit",
            "timezone": "UTC",
            "forecast_days": 3,
        },
        timeout=30,
        retries=1,  # fail fast so we can fall back to MET Norway
    )
    resp.raise_for_status()
    data = resp.json()
    blocks = data if isinstance(data, list) else [data]
    forecasts = [PointForecast(b["hourly"]["time"], b["hourly"]) for b in blocks]
    if len(forecasts) != len(points):
        raise WeatherError("Weather provider returned an unexpected number of locations.")
    return forecasts


@lru_cache(maxsize=2048)
def _met_point(lat_r: float, lon_r: float) -> PointForecast:
    """One MET Norway forecast, normalised to Open-Meteo units. Cached by rounded
    coordinate (~100m) so overlapping checkpoints across routes reuse one call."""
    resp = get_with_retry(
        MET_URL,
        params={"lat": lat_r, "lon": lon_r},
        headers={"User-Agent": MET_USER_AGENT},
        timeout=20,
        retries=2,
    )
    resp.raise_for_status()
    series = resp.json()["properties"]["timeseries"]
    times, wind, rain, snow, precip, temp, code = [], [], [], [], [], [], []
    for entry in series:
        nxt = entry.get("data", {}).get("next_1_hours")
        if not nxt:  # keep only hourly-resolution steps
            continue
        inst = entry["data"]["instant"]["details"]
        p_mm = nxt.get("details", {}).get("precipitation_amount", 0.0) or 0.0
        symbol = (nxt.get("summary", {}).get("symbol_code") or "").lower()
        is_snow = "snow" in symbol
        precip_in = p_mm / 25.4
        times.append(entry["time"].replace("Z", ""))
        wind.append((inst.get("wind_speed", 0.0) or 0.0) * 2.2369363)  # m/s -> mph
        temp.append((inst.get("air_temperature", 0.0) or 0.0) * 9 / 5 + 32)  # C -> F
        rain.append(0.0 if is_snow else precip_in)
        # Snowfall depth ~ 10x liquid-equivalent (standard 10:1 ratio), in inches.
        snow.append(precip_in * 10 if is_snow else 0.0)
        precip.append(precip_in)
        code.append(0)
        if len(times) >= FORECAST_HOURS:
            break
    hourly = {
        "wind_speed_10m": wind, "rain": rain, "snowfall": snow,
        "precipitation": precip, "temperature_2m": temp, "weather_code": code,
    }
    return PointForecast(times, hourly)


def _met_batch(points: list[tuple[float, float]]) -> list[PointForecast]:
    return [_met_point(round(lat, 3), round(lon, 3)) for lat, lon in points]


def get_forecasts(points: list[tuple[float, float]]) -> list[PointForecast]:
    """Batch-fetch hourly forecasts for a list of (lat, lon) points."""
    if not points:
        return []
    try:
        return _open_meteo_batch(points)
    except Exception as e:  # noqa: BLE001 - fall back to a cloud-friendly provider
        log.warning("Open-Meteo unavailable (%s: %s); using MET Norway", type(e).__name__, e)
    try:
        return _met_batch(points)
    except Exception as e:  # noqa: BLE001
        raise WeatherError(f"All weather providers failed: {type(e).__name__}: {e}")
