"""Shared HTTP helpers.

A generic User-Agent keeps us polite to free APIs without leaking any user
identity. ``get_with_retry`` retries transient rate-limit/5xx responses with
backoff, which matters on shared cloud IPs where free weather/geocoding
endpoints frequently return 429.
"""
from __future__ import annotations

import time

import requests

USER_AGENT = "weather-truck-routing/1.0 (assessment project)"

_RETRY_STATUS = {429, 500, 502, 503, 504}


def get_with_retry(url, *, params=None, headers=None, timeout=30, retries=3, backoff=1.5):
    """GET with retry on transient statuses. Returns the final Response; the
    caller still calls raise_for_status() to surface a persistent failure."""
    headers = {"User-Agent": USER_AGENT, **(headers or {})}
    last = None
    for attempt in range(retries + 1):
        resp = requests.get(url, params=params, headers=headers, timeout=timeout)
        if resp.status_code not in _RETRY_STATUS:
            return resp
        last = resp
        if attempt == retries:
            break
        retry_after = resp.headers.get("Retry-After")
        delay = float(retry_after) if (retry_after or "").isdigit() else backoff * (2**attempt)
        time.sleep(min(delay, 8))
    return last
