"""Geocoding via OpenStreetMap Nominatim (keyless, free)."""
from __future__ import annotations

import requests

from .http import USER_AGENT

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"


class GeocodeError(Exception):
    pass


def geocode(query: str) -> tuple[float, float]:
    """Return (lat, lon) for a free-text place/address query."""
    resp = requests.get(
        NOMINATIM_URL,
        params={"q": query, "format": "json", "limit": 1},
        headers={"User-Agent": USER_AGENT},
        timeout=15,
    )
    resp.raise_for_status()
    data = resp.json()
    if not data:
        raise GeocodeError(f"Could not geocode location: {query!r}")
    return float(data[0]["lat"]), float(data[0]["lon"])
