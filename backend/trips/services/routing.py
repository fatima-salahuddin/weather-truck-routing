"""Three distinct routes from public routing engines.

1. Valhalla's truck profile is asked for a route plus alternates.
2. If that gives fewer than three clearly different routes, we ask again through points to
   either side of the fastest route, and keep results that really use different roads.
3. Valhalla's public server refuses trips over about 930 miles, so those (and any Valhalla
   outage) use OSRM. OSRM has only a car profile, so its speeds are capped at truck speed.
"""
import logging
import re
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from functools import cached_property
from math import cos, hypot, radians

from django.core.cache import cache

from trips.errors import NoRouteFound, UpstreamError

from . import geo
from .http import request_json

logger = logging.getLogger(__name__)

VALHALLA_URL = "https://valhalla1.openstreetmap.de/route"
OSRM_URL = "https://router.project-osrm.org/route/v1/driving/"

ROUTES_WANTED = 3
VALHALLA_LIMIT_MI = 925  # straight-line length of one request (1,500 km)
TRUCK_TOP_SPEED_MPH = 65
EMPTY_TRUCK_LB = 33_000
MAX_GROSS_LB = 80_000  # US federal limit
CACHE_SECONDS = 6 * 3600

SAMPLE_MI = 0.5
CLEARLY_DIFFERENT = 0.75  # at most this share of a route may follow an earlier one
SLIGHTLY_DIFFERENT = 0.93
MAX_TIME_RATIO = 1.6
MAX_DOUBLED_BACK = 0.02


@dataclass
class Path:
    coords: list  # (lon, lat)
    knot_miles: list  # mileage and driving hours at known points along the route
    knot_hours: list
    roads: list  # main road names, longest first
    truck_profile: bool
    road_miles: dict = field(default_factory=dict)  # miles on every named road

    @cached_property
    def miles(self):
        return geo.cumulative_miles(self.coords)

    @property
    def distance(self):
        return self.miles[-1]

    @property
    def hours(self):
        return self.knot_hours[-1]

    def hours_at(self, mile):
        return geo.interpolate(mile, self.knot_miles, self.knot_hours)

    def point_at(self, mile):
        return geo.point_at(mile, self.coords, self.miles)

    @cached_property
    def samples(self):
        count = max(2, int(self.distance / SAMPLE_MI))
        return [self.point_at(self.distance * i / count) for i in range(count + 1)]

    @cached_property
    def cells(self):
        """Grid cells (about 1.4 miles) touched by the route, plus their neighbours."""
        out = set()
        for lon, lat in self.samples:
            x, y = round(lon * 50), round(lat * 50)
            out.update((x + i, y + j) for i in (-1, 0, 1) for j in (-1, 0, 1))
        return out


def shared_fraction(path, other):
    hits = sum((round(lon * 50), round(lat * 50)) in other.cells for lon, lat in path.samples)
    return hits / len(path.samples)


def doubled_back_fraction(path):
    """Share of a route that retraces itself, as happens when a via point is on a side road."""
    first_seen, repeats = {}, 0
    for i, (lon, lat) in enumerate(path.samples):
        cell = (round(lon * 200), round(lat * 200))
        if i - first_seen.setdefault(cell, i) > 3 / SAMPLE_MI:
            repeats += 1
    return repeats / len(path.samples)


def _main_roads(miles_by_road):
    ranked = sorted(miles_by_road, key=miles_by_road.get, reverse=True)
    highways = [r for r in ranked if re.match(r"(I|US) \d+$", r)]
    return (highways or ranked)[:3]


def telling_roads(paths):
    """For routes whose main roads read the same, the road that sets each one apart, or None."""
    out = []
    for path in paths:
        others = [p for p in paths if p is not path]
        extra = {}
        if any(set(p.roads) == set(path.roads) for p in others):
            extra = {
                road: miles - max(p.road_miles.get(road, 0) for p in others)
                for road, miles in path.road_miles.items()
                if road not in path.roads
            }
        best = max(extra, key=extra.get, default=None)
        out.append(best if best and extra[best] >= 1 else None)
    return out


def _road_name(text):
    return re.sub(r"^(I|US)[ -](\d+)\b.*$", r"\1 \2", text.strip())


def _truck_hours(seconds, miles):
    """Engine time, but never faster than a speed-limited truck.

    The cap is applied here and not inside the engine, because a capped engine sees no
    benefit in interstates and sends trucks down two-lane roads.
    """
    return max(seconds / 3600, miles / TRUCK_TOP_SPEED_MPH)


# --- Valhalla -------------------------------------------------------------------------


def _valhalla_path(trip):
    coords, knot_miles, knot_hours, roads = [], [0.0], [0.0], defaultdict(float)
    for leg in trip["legs"]:
        shape = geo.decode_polyline6(leg["shape"])
        coords += shape[1:] if coords else shape
        for step in leg["maneuvers"]:
            knot_miles.append(knot_miles[-1] + step["length"])
            knot_hours.append(knot_hours[-1] + _truck_hours(step["time"], step["length"]))
            if step.get("street_names"):
                roads[_road_name(step["street_names"][0])] += step["length"]
    path = Path(coords, knot_miles, knot_hours, _main_roads(roads), truck_profile=True, road_miles=dict(roads))
    # Match the engine's rounded step lengths to our own measured length.
    scale = path.distance / knot_miles[-1] if knot_miles[-1] else 1
    path.knot_miles = [m * scale for m in knot_miles]
    return path


def _valhalla(origin, destination, load_lb, via=None):
    start, end = ({"lon": p[0], "lat": p[1]} for p in (origin, destination))
    if not via:
        return [_valhalla_path(trip) for trip in _valhalla_trips([start, end], load_lb, alternates=2)]
    middle = {"lon": via[0], "lat": via[1], "search_filter": {"min_road_class": "trunk"}}
    if geo.haversine(origin, via) + geo.haversine(via, destination) < VALHALLA_LIMIT_MI:
        trips = _valhalla_trips([start, {**middle, "type": "through"}, end], load_lb)
        return [_valhalla_path(trip) for trip in trips]
    # Too long for one request, so ask for each half and join them.
    halves = [_valhalla_trips(pair, load_lb) for pair in ([start, middle], [middle, end])]
    if not all(halves):
        return []
    return [_valhalla_path({"legs": halves[0][0]["legs"] + halves[1][0]["legs"]})]


def _valhalla_trips(locations, load_lb, alternates=0):
    gross_lb = min(EMPTY_TRUCK_LB + load_lb, MAX_GROSS_LB)
    body = {
        "locations": locations,
        "costing": "truck",
        "costing_options": {"truck": {"weight": round(gross_lb / 2204.62, 2)}},
        "units": "miles",
        "directions_type": "maneuvers",
    }
    if alternates:
        body["alternates"] = alternates
    status, data = request_json("POST", VALHALLA_URL, service="truck routing", json=body, allow_status=(400,))
    if status == 400:
        logger.info("Valhalla declined: %s", data.get("error"))
        return []
    return [data["trip"], *(alt["trip"] for alt in data.get("alternates", []))]


# --- OSRM -----------------------------------------------------------------------------


def _osrm_path(route):
    coords = [tuple(c) for c in geo.decode_polyline6(route["geometry"])]
    knot_miles, knot_hours, roads = [0.0], [0.0], defaultdict(float)
    for leg in route["legs"]:
        for step in leg["steps"]:
            miles = step["distance"] / 1609.344
            hours = _truck_hours(step["duration"], miles)
            knot_miles.append(knot_miles[-1] + miles)
            knot_hours.append(knot_hours[-1] + hours)
            name = step.get("ref") or step.get("name")
            if name:
                roads[_road_name(name.split(";")[0])] += miles
    path = Path(coords, knot_miles, knot_hours, _main_roads(roads), truck_profile=False, road_miles=dict(roads))
    scale = path.distance / knot_miles[-1] if knot_miles[-1] else 1
    path.knot_miles = [m * scale for m in knot_miles]
    return path


def _osrm(origin, destination, load_lb, via=None):
    points = [origin, via, destination] if via else [origin, destination]
    params = {
        "overview": "full", "geometries": "polyline6", "steps": "true",
        "alternatives": "false" if via else "3",
    }
    if via:
        params["continue_straight"] = "true"
    url = OSRM_URL + ";".join(f"{lon:.5f},{lat:.5f}" for lon, lat in points)
    status, data = request_json("GET", url, service="routing", params=params, allow_status=(400,))
    if status == 400 or data.get("code") != "Ok":
        return []
    return [_osrm_path(route) for route in data["routes"]]


# --- Choosing three -------------------------------------------------------------------


def side_points(path, share):
    """Two points either side of the route's middle, `share` of the trip length away."""
    (ax, ay), (bx, by) = path.coords[0], path.coords[-1]
    mx, my = path.point_at(path.distance / 2)
    squeeze = cos(radians(my))
    dx, dy = (bx - ax) * squeeze, by - ay
    length = hypot(dx, dy) or 1e-9
    offset = min(share * length, 3.0)
    ox, oy = -dy / length * offset / squeeze, dx / length * offset
    return [(mx + ox, my + oy), (mx - ox, my - oy)]


def pick_distinct(paths, limit=ROUTES_WANTED, max_shared=CLEARLY_DIFFERENT, chosen=()):
    """Take routes fastest first, skipping slow ones, spurs and near-copies."""
    ranked = sorted(paths, key=lambda p: p.hours)
    chosen = list(chosen)
    for path in ranked:
        if len(chosen) == limit:
            break
        if any(path is c for c in chosen) or path.hours > ranked[0].hours * MAX_TIME_RATIO:
            continue
        if chosen and doubled_back_fraction(path) > MAX_DOUBLED_BACK:
            continue
        if all(shared_fraction(path, c) <= max_shared for c in chosen):
            chosen.append(path)
    return chosen


def _gather(engine, origin, destination, load_lb):
    pool = engine(origin, destination, load_lb)
    if not pool:
        return []
    chosen = pick_distinct(pool)
    for share in (0.15, 0.3):
        if len(chosen) == ROUTES_WANTED:
            return chosen
        fastest = min(pool, key=lambda p: p.hours)

        def through(via):
            try:
                return engine(origin, destination, load_lb, via)
            except UpstreamError:
                return []  # an extra option is nice to have; do not fail the trip

        with ThreadPoolExecutor(2) as threads:
            for extra in threads.map(through, side_points(fastest, share)):
                pool += extra
        chosen = pick_distinct(pool)
    # Short trips and lonely corridors may not have three clearly different roads.
    return pick_distinct(pool, max_shared=SLIGHTLY_DIFFERENT, chosen=chosen)


def find_routes(origin, destination, load_lb):
    """Up to three Paths, fastest first."""
    key = "routes:%.5f,%.5f:%.5f,%.5f:%d" % (*origin, *destination, load_lb)
    paths = cache.get(key)
    if paths:
        return paths
    try:
        paths = _gather(_valhalla, origin, destination, load_lb)
    except UpstreamError:
        logger.warning("Truck routing unavailable, using OSRM")
        paths = []
    paths = paths or _gather(_osrm, origin, destination, load_lb)
    if not paths:
        raise NoRouteFound()
    paths.sort(key=lambda p: p.hours)
    cache.set(key, paths, CACHE_SECONDS)
    return paths
