"""Hourly forecasts from Open-Meteo for many places at once."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from math import ceil, floor
from os import environ

from django.core.cache import cache

from trips.errors import UpstreamError

from .http import request_json
from .risk import Weather

# The free service needs no key. A paid key raises the per-minute limit on a busy host.
API_KEY = environ.get("OPEN_METEO_API_KEY", "")
OPEN_METEO_URL = f"https://{'customer-' if API_KEY else ''}api.open-meteo.com/v1/forecast"
FIELDS = ("wind_speed_10m", "wind_gusts_10m", "rain", "showers", "snowfall")
BATCH = 100
CACHE_SECONDS = 30 * 60
# Points in the same small cell share one forecast. The finest cell is under a mile. Only long
# trips with dense checkpoints use coarser ones, because the free service allows 600 places a
# minute. The request always uses a real point on the road, never the middle of a cell: the
# service adjusts for ground height, and a peak beside a mountain pass can have snow while the
# road has rain.
CELL_SIZES = (0.01, 0.05, 0.1, 0.2, 0.3)
MAX_CELLS = 350
# Forecasts are fetched in fixed blocks of time, so changing the load, spacing or departure
# hour reuses what is already cached.
BLOCK_HOURS = 12
MIN_WINDOW_HOURS = 72


def snap(point, size):
    return round(round(point[0] / size) * size, 2), round(round(point[1] / size) * size, 2)


class Forecast:
    """Hourly weather for one place, starting at `start` (UTC, on the hour)."""

    def __init__(self, start, hourly):
        self.start = start
        self.wind = hourly["wind_speed_10m"]
        self.gust = hourly["wind_gusts_10m"]
        self.snow = hourly["snowfall"]
        self.rain = [
            None if rain is None else rain + (showers or 0.0)
            for rain, showers in zip(hourly["rain"], hourly["showers"])
        ]

    def at(self, when):
        """Weather at one moment.

        Wind is a reading on the hour, so it is interpolated. Rain and snow are totals for
        the hour that ENDS at each timestamp, so 14:20 must use the 15:00 value.

        Values keep the precision the service publishes (0.1 mph, 0.001 in). The app judges
        and shows the same number, so a level can never contradict the reading beside it.
        """
        hours = (when - self.start).total_seconds() / 3600
        before, after = floor(hours), ceil(hours)
        total_at = before + 1
        if before < 0 or total_at >= len(self.wind):
            raise UpstreamError("The forecast does not reach far enough for this trip.")
        share = hours - before

        def reading(series):
            a, b = series[before], series[after]
            return None if a is None or b is None else a + (b - a) * share

        wind, rain, snow = reading(self.wind), self.rain[total_at], self.snow[total_at]
        if wind is None or rain is None or snow is None:
            # Missing data must never be shown as safe weather.
            raise UpstreamError("The forecast is incomplete for part of this trip. Try an earlier departure.")
        gust = reading(self.gust)
        return Weather(round(wind, 1), round(rain, 3), round(snow, 3), None if gust is None else round(gust, 1))


def _fetch(points, start, end):
    params = {
        "latitude": ",".join(str(lat) for _, lat in points),
        "longitude": ",".join(str(lon) for lon, _ in points),
        "hourly": ",".join(FIELDS),
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "timezone": "GMT",
        "start_hour": start.strftime("%Y-%m-%dT%H:%M"),
        "end_hour": end.strftime("%Y-%m-%dT%H:%M"),
    }
    if API_KEY:
        params["apikey"] = API_KEY
    _, data = request_json("GET", OPEN_METEO_URL, service="weather", params=params)
    rows = data if isinstance(data, list) else [data]
    if len(rows) != len(points):
        raise UpstreamError("The weather service returned an unexpected answer. Please try again.")
    return [Forecast(start, row["hourly"]) for row in rows]


class ForecastSet:
    """Forecasts for a group of points; `at` finds the one nearest to a point."""

    def __init__(self, by_cell, size):
        self.by_cell = by_cell
        self.size = size

    def at(self, point, when):
        return self.by_cell[snap(point, self.size)].at(when)


def fetch_window(start, end):
    """Round a period out to whole blocks in UTC."""
    start = start.astimezone(timezone.utc)
    first = start.replace(hour=start.hour // BLOCK_HOURS * BLOCK_HOURS, minute=0, second=0, microsecond=0)
    needed = (end - first).total_seconds() / 3600 + 2
    hours = max(MIN_WINDOW_HOURS, ceil(needed / BLOCK_HOURS) * BLOCK_HOURS)
    return first, first + timedelta(hours=hours)


def get_forecasts(points, start, end):
    """Forecasts covering start to end for every point."""
    start, end = fetch_window(start, end)
    for size in CELL_SIZES:
        cells = {}  # cell -> the first real point inside it
        for point in points:
            cells.setdefault(snap(point, size), (round(point[0], 5), round(point[1], 5)))
        if len(cells) <= MAX_CELLS:
            break

    def key(cell):
        return f"wx:{size}:{cell[0]}:{cell[1]}:{start:%Y%m%d%H}:{end:%Y%m%d%H}"

    found = {c: f for c in cells if (f := cache.get(key(c)))}
    missing = [c for c in cells if c not in found]
    batches = [missing[i : i + BATCH] for i in range(0, len(missing), BATCH)]
    if batches:
        with ThreadPoolExecutor(3) as threads:
            for batch, forecasts in zip(batches, threads.map(lambda b: _fetch([cells[c] for c in b], start, end), batches)):
                for cell, forecast in zip(batch, forecasts):
                    found[cell] = forecast
                    cache.set(key(cell), forecast, CACHE_SECONDS)
    return ForecastSet(found, size)


def now_utc():
    return datetime.now(timezone.utc)
