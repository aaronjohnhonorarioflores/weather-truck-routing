"""
Weather via Open-Meteo (keyless, free). Open-Meteo accepts many coordinates in
a single request (comma-separated lat/lon), so we fetch every checkpoint on a
route in one call and keep the full 0-48h hourly series. The arrival-hour slice
drives risk classification; the whole series powers the forecast-slider heatmap.
"""
from __future__ import annotations

from datetime import datetime, timezone

import requests

from .http import USER_AGENT

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
FORECAST_HOURS = 49  # 0..48 inclusive

HOURLY_VARS = ["wind_speed_10m", "precipitation", "rain", "snowfall", "temperature_2m", "weather_code"]


class WeatherError(Exception):
    pass


class PointForecast:
    """Full hourly forecast for a single coordinate."""

    def __init__(self, times: list[str], hourly: dict):
        # ``times`` are ISO8601 UTC strings on the hour.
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
        """Nearest hourly index to ``when``."""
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
        """0-48h intensity series for the heatmap (one entry per hour)."""
        return [self.sample(i) for i in range(min(FORECAST_HOURS, len(self.epochs)))]


def get_forecasts(points: list[tuple[float, float]]) -> list[PointForecast]:
    """Batch-fetch hourly forecasts for a list of (lat, lon) points."""
    if not points:
        return []
    lats = ",".join(f"{lat:.4f}" for lat, _ in points)
    lons = ",".join(f"{lon:.4f}" for _, lon in points)
    resp = requests.get(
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
        headers={"User-Agent": USER_AGENT},
        timeout=30,
    )
    resp.raise_for_status()
    data = resp.json()
    # Open-Meteo returns a single object for one location, a list for many.
    blocks = data if isinstance(data, list) else [data]
    forecasts = [PointForecast(b["hourly"]["time"], b["hourly"]) for b in blocks]
    if len(forecasts) != len(points):
        raise WeatherError("Weather provider returned an unexpected number of locations.")
    return forecasts
