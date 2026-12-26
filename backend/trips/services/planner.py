"""Turns a trip request into scored routes, and builds the corridor heatmap."""
from datetime import timedelta
from math import ceil, cos, floor, radians
from zoneinfo import ZoneInfo

from tzfpy import get_tz

from . import geo
from .recommend import recommend
from .risk import Level, assess, shades
from .routing import find_routes, telling_roads
from .weather import get_forecasts

HEATMAP_HOURS = 48
CORRIDOR_MI = (15, 40)  # narrowest and widest distance shown either side of a route
MAX_CORRIDOR_POINTS = 150
GRID_STEPS = (0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.65, 0.8, 1.0, 1.25, 1.5)


def local_departure(naive, origin):
    """The driver types a clock time at the origin. Attach that place's time zone."""
    return naive.replace(tzinfo=ZoneInfo(get_tz(*origin) or "UTC"))


def checkpoint_miles(distance, interval):
    """0, interval, 2 x interval ... and always the destination."""
    miles = [i * interval for i in range(ceil(distance / interval))]
    # A last checkpoint almost on top of the destination would add nothing.
    if len(miles) > 1 and distance - miles[-1] < interval * 0.1:
        miles.pop()
    return [*miles, distance]


def stretch_bounds(miles):
    """Each checkpoint stands for the road halfway to its neighbours."""
    middles = [(a + b) / 2 for a, b in zip(miles, miles[1:])]
    return list(zip([miles[0], *middles], [*middles, miles[-1]]))


def summarise(levels, bounds, hours):
    by_level = [0.0] * len(Level)
    for level, (start, end) in zip(levels, bounds):
        by_level[level] += end - start
    total = sum(by_level) or 1.0
    return {
        "distance_mi": round(total, 1),
        "hours": round(hours, 3),
        "miles_by_level": [round(m, 1) for m in by_level],
        "average_risk": round(sum(level * m for level, m in enumerate(by_level)) / total, 3),
        "worst_level": max(levels),
    }


def _segments(path, levels, bounds):
    """Join neighbouring stretches with the same level into one map line."""
    runs = []
    for level, (start, end) in zip(levels, bounds):
        if runs and runs[-1][0] == level:
            runs[-1][2] = end
        else:
            runs.append([level, start, end])
    return [
        {
            "level": int(level),
            "coordinates": [
                [round(lon, 5), round(lat, 5)]
                for lon, lat in geo.simplify(geo.slice_between(start, end, path.coords, path.miles))
            ],
        }
        for level, start, end in runs
    ]


def _label_point(path, others):
    """A spot for the map label, as far as possible from the other routes."""
    middle = [path.point_at(path.distance * i / 40) for i in range(6, 35)]
    if not others:
        return middle[len(middle) // 2]
    rivals = [o.point_at(o.distance * i / 60) for o in others for i in range(61)]
    return max(middle, key=lambda p: min(geo.haversine(p, r) for r in rivals))


def corridor_grid(paths):
    """Evenly spaced forecast points covering a band around all the routes."""
    samples = [p.point_at(p.distance * i / n) for p in paths for n in [max(2, ceil(p.distance / 12))] for i in range(n + 1)]
    narrowest, widest = CORRIDOR_MI
    radius = min(widest, max(narrowest, max(p.distance for p in paths) * 0.05))
    for step in GRID_STEPS:
        reach = radius + step * geo.MILES_PER_DEGREE_LAT * 0.5
        cells = set()
        for lon, lat in samples:
            d_lat = reach / geo.MILES_PER_DEGREE_LAT
            d_lon = d_lat / cos(radians(lat))
            for x in range(ceil((lon - d_lon) / step), floor((lon + d_lon) / step) + 1):
                for y in range(ceil((lat - d_lat) / step), floor((lat + d_lat) / step) + 1):
                    if (x, y) not in cells and geo.haversine((lon, lat), (x * step, y * step)) <= reach:
                        cells.add((x, y))
        if len(cells) <= MAX_CORRIDOR_POINTS:
            break
    return {
        "step_deg": step,
        "radius_mi": round(radius, 1),
        "points": [[round(x * step, 3), round(y * step, 3)] for x, y in sorted(cells)],
    }


def build_plan(origin, destination, departure, load_lb, interval_mi):
    paths = find_routes(origin, destination, load_lb)
    stops = [
        [(mile, path.point_at(mile), departure + timedelta(hours=path.hours_at(mile)))
         for mile in checkpoint_miles(path.distance, interval_mi)]
        for path in paths
    ]
    last_eta = max(route[-1][2] for route in stops)
    forecasts = get_forecasts([point for route in stops for _, point, _ in route], departure, last_eta)

    routes = []
    for letter, path, via, route in zip("ABC", paths, telling_roads(paths), stops):
        bounds = stretch_bounds([mile for mile, _, _ in route])
        checkpoints, levels = [], []
        for (mile, point, eta), (start, end) in zip(route, bounds):
            weather = forecasts.at(point, eta)
            result = assess(weather, load_lb)
            levels.append(int(result.level))
            zone = get_tz(*point) or "UTC"
            checkpoints.append({
                "mile": round(mile, 1),
                "lon": round(point[0], 5),
                "lat": round(point[1], 5),
                "hour": round((eta - departure).total_seconds() / 3600, 3),
                "eta": eta.astimezone(ZoneInfo(zone)).isoformat(timespec="minutes"),
                "time_zone": zone,
                "stretch_mi": round(end - start, 1),
                "wind_mph": weather.wind_mph,
                "gust_mph": weather.gust_mph,
                "rain_in_hr": weather.rain_in_hr,
                "snow_in_hr": weather.snow_in_hr,
                "level": int(result.level),
                "cause": result.cause,
                "load_rule": result.load_rule,
            })
        others = [p for p in paths if p is not path]
        label = _label_point(path, others)
        routes.append({
            "id": letter,
            "roads": path.roads,
            "via": via,
            "truck_profile": path.truck_profile,
            "summary": summarise(levels, bounds, path.hours),
            "label_at": [round(label[0], 5), round(label[1], 5)],
            "segments": _segments(path, levels, bounds),
            "checkpoints": checkpoints,
        })
    return {
        "departure": departure.isoformat(timespec="minutes"),
        "time_zone": str(departure.tzinfo),
        "load_lb": load_lb,
        "interval_mi": interval_mi,
        "routes": routes,
        "recommendation": recommend(routes),
        "corridor": corridor_grid(paths),
    }


def build_heatmap(points, departure, load_lb):
    """Risk shade for wind, rain and snow at each point, hourly from departure to +48 h.

    Shades are sent as whole hundredths (level 2.35 becomes 235) to keep the answer small.
    """
    forecasts = get_forecasts(points, departure, departure + timedelta(hours=HEATMAP_HOURS))
    layers = {"wind": [], "rain": [], "snow": []}
    for point in points:
        hours = [
            shades(forecasts.at(point, departure + timedelta(hours=h)), load_lb)
            for h in range(HEATMAP_HOURS + 1)
        ]
        for name, series in zip(layers, zip(*hours)):
            layers[name].append([round(value * 100) for value in series])
    return {"hours": HEATMAP_HOURS, "layers": layers}
