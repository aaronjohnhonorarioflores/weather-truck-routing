"""
Weather-risk engine.

This module is the correctness-critical core of the app. It is deliberately
kept pure (no I/O, no framework imports) so it is trivial to unit test and
reason about. See ``tests.py`` for the full truth table.

Risk thresholds (per the assessment spec)
-----------------------------------------
Condition  Low        Moderate   High       Severe     No Travel
Wind       <25 mph    25-34      35-44      45-54      >=55 mph
Rain       <0.10 in/h 0.10-0.25  0.25-0.50  0.50-1.00  >1.00 in/h
Snow       <0.5 in/h  0.5-1.0    1.0-2.0    2.0-3.0    >3.0 in/h

Load rules (override, based on wind speed)
------------------------------------------
* wind >= 55 mph              -> No Travel (any load)
* wind 45-54 + load > 30,000  -> No Travel
* wind 35-44 + load > 40,000  -> Severe (floor)
"""
from __future__ import annotations

from dataclasses import dataclass

# Ordinal risk levels. Higher == worse. Order matters for max()/comparisons.
LOW = 0
MODERATE = 1
HIGH = 2
SEVERE = 3
NO_TRAVEL = 4

LEVEL_NAMES = {
    LOW: "Low",
    MODERATE: "Moderate",
    HIGH: "High",
    SEVERE: "Severe",
    NO_TRAVEL: "No Travel",
}


def level_name(level: int) -> str:
    return LEVEL_NAMES[level]


def wind_risk(mph: float) -> int:
    """Classify wind speed in mph."""
    if mph < 25:
        return LOW
    if mph < 35:
        return MODERATE
    if mph < 45:
        return HIGH
    if mph < 55:
        return SEVERE
    return NO_TRAVEL


def rain_risk(in_per_hr: float) -> int:
    """Classify liquid precipitation rate in inches/hour."""
    if in_per_hr < 0.10:
        return LOW
    if in_per_hr < 0.25:
        return MODERATE
    if in_per_hr < 0.50:
        return HIGH
    if in_per_hr <= 1.00:
        return SEVERE
    return NO_TRAVEL


def snow_risk(in_per_hr: float) -> int:
    """Classify snowfall rate in inches/hour."""
    if in_per_hr < 0.5:
        return LOW
    if in_per_hr < 1.0:
        return MODERATE
    if in_per_hr < 2.0:
        return HIGH
    if in_per_hr <= 3.0:
        return SEVERE
    return NO_TRAVEL


def load_adjustment(wind_mph: float, load_lb: float) -> int:
    """
    Minimum risk level forced by the wind + load interaction rules.
    Returns LOW when no rule applies (i.e. no floor imposed).
    """
    if wind_mph >= 55:
        return NO_TRAVEL
    if 45 <= wind_mph < 55 and load_lb > 30_000:
        return NO_TRAVEL
    if 35 <= wind_mph < 45 and load_lb > 40_000:
        return SEVERE
    return LOW


@dataclass
class CheckpointRisk:
    level: int
    wind_level: int
    rain_level: int
    snow_level: int
    load_level: int  # floor imposed by load rules

    @property
    def name(self) -> str:
        return level_name(self.level)

    def driver(self) -> str:
        """Human-readable reason the overall level was assigned."""
        contributors = {
            "wind": self.wind_level,
            "rain": self.rain_level,
            "snow": self.snow_level,
            "load": self.load_level,
        }
        return max(contributors, key=contributors.get)


def classify_checkpoint(
    *, wind_mph: float, rain_in_hr: float, snow_in_hr: float, load_lb: float
) -> CheckpointRisk:
    """Combine every condition + the load floor into one checkpoint risk."""
    w = wind_risk(wind_mph)
    r = rain_risk(rain_in_hr)
    s = snow_risk(snow_in_hr)
    load = load_adjustment(wind_mph, load_lb)
    overall = max(w, r, s, load)
    return CheckpointRisk(
        level=overall, wind_level=w, rain_level=r, snow_level=s, load_level=load
    )


@dataclass
class RouteScore:
    """Aggregate metrics used to rank a route. Lower sort key == better."""

    no_travel_miles: float
    severe_miles: float
    high_miles: float
    avg_risk: float
    duration_s: float

    def sort_key(self):
        # Routes with any "No Travel" mile are effectively impassable and are
        # pushed to the bottom, then we apply the spec's preference order:
        # fewest Severe -> fewest High -> lowest average risk -> shortest time.
        return (
            1 if self.no_travel_miles > 0 else 0,
            self.severe_miles,
            self.high_miles,
            self.avg_risk,
            self.duration_s,
        )


def score_route(checkpoints: list[dict], duration_s: float) -> RouteScore:
    """
    ``checkpoints`` is a list of dicts each with ``risk_level`` (int) and
    ``segment_miles`` (the stretch of road that checkpoint represents).
    Average risk is distance-weighted so long low-risk stretches aren't
    unfairly penalised by a few dense checkpoints.
    """
    total_miles = sum(c["segment_miles"] for c in checkpoints) or 1.0
    severe = sum(c["segment_miles"] for c in checkpoints if c["risk_level"] == SEVERE)
    high = sum(c["segment_miles"] for c in checkpoints if c["risk_level"] == HIGH)
    no_travel = sum(
        c["segment_miles"] for c in checkpoints if c["risk_level"] == NO_TRAVEL
    )
    weighted = sum(c["risk_level"] * c["segment_miles"] for c in checkpoints)
    return RouteScore(
        no_travel_miles=round(no_travel, 2),
        severe_miles=round(severe, 2),
        high_miles=round(high, 2),
        avg_risk=round(weighted / total_miles, 3),
        duration_s=duration_s,
    )
