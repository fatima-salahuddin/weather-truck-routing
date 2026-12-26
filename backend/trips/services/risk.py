"""The assessment's risk and load rules. This is the only place they are written down.

Levels are 0 Low, 1 Moderate, 2 High, 3 Severe, 4 No Travel.

The brief gives whole-number bands (25-34, 35-44 mph). Forecast wind is a decimal, so each
band starts at its lower limit: 34.6 mph is Moderate and 35.0 mph is High. For rain and
snow the brief says No Travel is strictly above 1.00 and 3.0, so exactly 1.00 is Severe.
"""
from dataclasses import dataclass
from enum import IntEnum


class Level(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4


# Values where Moderate, High, Severe and No Travel begin.
WIND_MPH = (25.0, 35.0, 45.0, 55.0)
RAIN_IN_HR = (0.10, 0.25, 0.50, 1.00)
SNOW_IN_HR = (0.5, 1.0, 2.0, 3.0)

SEVERE_AT_35_MPH_ABOVE_LB = 40_000
NO_TRAVEL_AT_45_MPH_ABOVE_LB = 30_000


@dataclass(frozen=True)
class Weather:
    wind_mph: float
    rain_in_hr: float
    snow_in_hr: float
    gust_mph: float | None = None


@dataclass(frozen=True)
class Assessment:
    level: Level
    cause: str  # "wind", "rain", "snow" or "none"
    load_rule: bool  # True when the load, not the wind alone, set the level


def wind_level(mph, load_lb):
    """Return (level, load_rule_applied)."""
    base = Level(sum(mph >= limit for limit in WIND_MPH))
    if base == Level.SEVERE and load_lb > NO_TRAVEL_AT_45_MPH_ABOVE_LB:
        return Level.NO_TRAVEL, True
    if base == Level.HIGH and load_lb > SEVERE_AT_35_MPH_ABOVE_LB:
        return Level.SEVERE, True
    return base, False


def precipitation_level(rate, limits):
    *lower, no_travel_above = limits
    if rate > no_travel_above:
        return Level.NO_TRAVEL
    return Level(sum(rate >= limit for limit in lower))


def assess(weather, load_lb):
    """The worst single condition decides the level."""
    wind, load_rule = wind_level(weather.wind_mph, load_lb)
    levels = {
        "wind": wind,
        "rain": precipitation_level(weather.rain_in_hr, RAIN_IN_HR),
        "snow": precipitation_level(weather.snow_in_hr, SNOW_IN_HR),
    }
    cause = max(levels, key=levels.get)
    level = levels[cause]
    if level == Level.LOW:
        cause = "none"
    return Assessment(level, cause, load_rule and cause == "wind")


def shade(value, limits, level):
    """Level plus how far the value is through its band (0-0.99), for smooth map colours.

    The whole-number part always equals the level, so the colours cannot disagree with
    the rules.
    """
    band = sum(value >= limit for limit in limits)
    if band >= len(limits):
        return float(level)
    low = limits[band - 1] if band else 0.0
    return level + min(0.99, max(0.0, (value - low) / (limits[band] - low)))


def shades(weather, load_lb):
    """Shade for wind, rain and snow, with the load rules included in wind."""
    return (
        shade(weather.wind_mph, WIND_MPH, wind_level(weather.wind_mph, load_lb)[0]),
        shade(weather.rain_in_hr, RAIN_IN_HR, precipitation_level(weather.rain_in_hr, RAIN_IN_HR)),
        shade(weather.snow_in_hr, SNOW_IN_HR, precipitation_level(weather.snow_in_hr, SNOW_IN_HR)),
    )
