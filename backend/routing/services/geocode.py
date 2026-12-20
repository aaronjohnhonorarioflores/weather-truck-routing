"""
Geocoding (place/address -> lat,lon), keyless.

Primary provider is Photon (https://photon.komoot.io), which is OpenStreetMap-
based and, unlike Nominatim, does not block datacenter/cloud IPs - important for
hosted deployments. Nominatim is kept as a fallback for the rare query Photon
misses.
"""
from __future__ import annotations

import requests

from .http import USER_AGENT

PHOTON_URL = "https://photon.komoot.io/api/"
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"


class GeocodeError(Exception):
    pass


def _photon(query: str):
    resp = requests.get(
        PHOTON_URL,
        params={"q": query, "limit": 1},
        headers={"User-Agent": USER_AGENT},
        timeout=15,
    )
    resp.raise_for_status()
    feats = (resp.json() or {}).get("features") or []
    if not feats:
        return None
    lon, lat = feats[0]["geometry"]["coordinates"][:2]
    return float(lat), float(lon)


def _nominatim(query: str):
    resp = requests.get(
        NOMINATIM_URL,
        params={"q": query, "format": "json", "limit": 1},
        headers={"User-Agent": USER_AGENT},
        timeout=15,
    )
    resp.raise_for_status()
    data = resp.json()
    if not data:
        return None
    return float(data[0]["lat"]), float(data[0]["lon"])


def geocode(query: str) -> tuple[float, float]:
    """Return (lat, lon) for a free-text place/address query."""
    for provider in (_photon, _nominatim):
        try:
            result = provider(query)
        except Exception:  # noqa: BLE001 - try the next provider on any failure
            result = None
        if result is not None:
            return result
    raise GeocodeError(f"Could not geocode location: {query!r}")
