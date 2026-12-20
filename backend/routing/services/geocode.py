"""
Geocoding (place/address -> lat,lon), keyless, cloud-friendly.

Providers are tried in order and the first hit wins:
  1. Open-Meteo geocoding - same provider family as the weather API, reliable
     from datacenter/cloud IPs. Matches by place name, with an optional
     state/country hint from a "City, ST" style query.
  2. Photon (OpenStreetMap) - handles fuller address strings.
  3. Nominatim (OpenStreetMap) - last resort; blocks some cloud IPs.
Each provider's failure is logged so hosted issues are diagnosable.
"""
from __future__ import annotations

import logging
from functools import lru_cache

from .http import get_with_retry

OPEN_METEO_GEO = "https://geocoding-api.open-meteo.com/v1/search"
PHOTON_URL = "https://photon.komoot.io/api/"
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"

log = logging.getLogger(__name__)


class GeocodeError(Exception):
    pass


def _open_meteo(query: str):
    parts = [p.strip() for p in query.split(",") if p.strip()]
    name = parts[0]
    hint = parts[1].lower() if len(parts) > 1 else None
    resp = get_with_retry(
        OPEN_METEO_GEO,
        params={"name": name, "count": 10, "language": "en", "format": "json"},
        timeout=15,
    )
    resp.raise_for_status()
    results = (resp.json() or {}).get("results") or []
    if not results:
        return None
    if hint:
        for r in results:
            fields = [
                str(r.get("admin1", "")).lower(),
                str(r.get("country", "")).lower(),
                str(r.get("country_code", "")).lower(),
            ]
            if any(hint == f or (len(hint) > 1 and hint in f) for f in fields):
                return float(r["latitude"]), float(r["longitude"])
    return float(results[0]["latitude"]), float(results[0]["longitude"])


def _photon(query: str):
    resp = get_with_retry(
        PHOTON_URL,
        params={"q": query, "limit": 1},
        timeout=15,
    )
    resp.raise_for_status()
    feats = (resp.json() or {}).get("features") or []
    if not feats:
        return None
    lon, lat = feats[0]["geometry"]["coordinates"][:2]
    return float(lat), float(lon)


def _nominatim(query: str):
    resp = get_with_retry(
        NOMINATIM_URL,
        params={"q": query, "format": "json", "limit": 1},
        timeout=15,
    )
    resp.raise_for_status()
    data = resp.json()
    if not data:
        return None
    return float(data[0]["lat"]), float(data[0]["lon"])


@lru_cache(maxsize=512)
def geocode(query: str) -> tuple[float, float]:
    """Return (lat, lon) for a free-text place/address query. Cached, since the
    same places are looked up repeatedly and this cuts load on the free APIs."""
    for provider in (_open_meteo, _photon, _nominatim):
        try:
            result = provider(query)
        except Exception as e:  # noqa: BLE001 - fall through to the next provider
            log.warning("geocoder %s failed for %r: %s: %s", provider.__name__, query, type(e).__name__, e)
            result = None
        if result is not None:
            return result
        log.warning("geocoder %s returned no match for %r", provider.__name__, query)
    raise GeocodeError(f"Could not geocode location: {query!r}")
