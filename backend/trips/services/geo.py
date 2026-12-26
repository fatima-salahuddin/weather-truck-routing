"""Small geometry helpers. Points are (lon, lat) in degrees; distances are miles."""
from bisect import bisect_right
from math import asin, cos, radians, sin, sqrt

EARTH_RADIUS_MI = 3958.8
MILES_PER_DEGREE_LAT = 69.0


def haversine(a, b):
    lon1, lat1, lon2, lat2 = map(radians, (a[0], a[1], b[0], b[1]))
    h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_MI * asin(min(1.0, sqrt(h)))


def cumulative_miles(coords):
    total, out = 0.0, [0.0]
    for a, b in zip(coords, coords[1:]):
        total += haversine(a, b)
        out.append(total)
    return out


def interpolate(x, xs, ys):
    """Linear interpolation on sorted xs, held constant outside the range."""
    if x <= xs[0]:
        return ys[0]
    if x >= xs[-1]:
        return ys[-1]
    i = bisect_right(xs, x)
    x0, x1 = xs[i - 1], xs[i]
    share = (x - x0) / (x1 - x0) if x1 > x0 else 0.0
    return ys[i - 1] + (ys[i] - ys[i - 1]) * share


def point_at(mile, coords, miles):
    if mile <= 0:
        return coords[0]
    if mile >= miles[-1]:
        return coords[-1]
    i = bisect_right(miles, mile)
    span = miles[i] - miles[i - 1]
    share = (mile - miles[i - 1]) / span if span else 0.0
    a, b = coords[i - 1], coords[i]
    return (a[0] + (b[0] - a[0]) * share, a[1] + (b[1] - a[1]) * share)


def slice_between(start, end, coords, miles):
    """The part of a line between two mileages, including both end points."""
    lo, hi = bisect_right(miles, start), bisect_right(miles, end)
    inner = [c for c, m in zip(coords[lo:hi], miles[lo:hi]) if start < m < end]
    return [point_at(start, coords, miles), *inner, point_at(end, coords, miles)]


def simplify(coords, tolerance_mi=0.03):
    """Douglas-Peucker line simplification, iterative so long routes cannot overflow the stack."""
    if len(coords) < 3:
        return list(coords)
    x_scale = MILES_PER_DEGREE_LAT * cos(radians(coords[len(coords) // 2][1]))
    pts = [(lon * x_scale, lat * MILES_PER_DEGREE_LAT) for lon, lat in coords]
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    limit = tolerance_mi**2
    stack = [(0, len(pts) - 1)]
    while stack:
        first, last = stack.pop()
        ax, ay = pts[first]
        dx, dy = pts[last][0] - ax, pts[last][1] - ay
        length_sq = dx * dx + dy * dy
        worst, index = limit, None
        for i in range(first + 1, last):
            px, py = pts[i][0] - ax, pts[i][1] - ay
            t = max(0.0, min(1.0, (px * dx + py * dy) / length_sq)) if length_sq else 0.0
            ex, ey = px - t * dx, py - t * dy
            d = ex * ex + ey * ey
            if d > worst:
                worst, index = d, i
        if index is not None:
            keep[index] = True
            stack += [(first, index), (index, last)]
    return [c for c, k in zip(coords, keep) if k]


def decode_polyline6(encoded):
    coords, index, lat, lon = [], 0, 0, 0
    while index < len(encoded):
        deltas = []
        for _ in range(2):
            shift = result = 0
            while True:
                byte = ord(encoded[index]) - 63
                index += 1
                result |= (byte & 0x1F) << shift
                shift += 5
                if byte < 0x20:
                    break
            deltas.append(~(result >> 1) if result & 1 else result >> 1)
        lat += deltas[0]
        lon += deltas[1]
        coords.append((lon / 1e6, lat / 1e6))
    return coords
