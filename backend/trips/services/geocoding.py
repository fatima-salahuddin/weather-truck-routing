"""Place search through Photon (OpenStreetMap data), limited to the contiguous US."""
from django.core.cache import cache

from .http import request_json

PHOTON_URL = "https://photon.komoot.io/api/"
US_BOUNDS = (-125.0, 24.4, -66.9, 49.4)  # west, south, east, north
CACHE_SECONDS = 24 * 3600


def inside_us_bounds(lon, lat):
    west, south, east, north = US_BOUNDS
    return west <= lon <= east and south <= lat <= north


def _label(props):
    street = " ".join(filter(None, [props.get("housenumber"), props.get("street")]))
    parts = [props.get("name"), street, props.get("city") or props.get("county"), props.get("state")]
    unique = []
    for part in parts:
        if part and part not in unique:
            unique.append(part)
    return ", ".join(unique)


def search_places(query):
    key = "places:" + query.lower().encode().hex()[:200]
    found = cache.get(key)
    if found is not None:
        return found
    params = {"q": query, "limit": 10, "lang": "en", "bbox": ",".join(map(str, US_BOUNDS))}
    _, data = request_json("GET", PHOTON_URL, service="place search", params=params, timeout=8)
    places, seen = [], set()
    for feature in data.get("features", []):
        props = feature["properties"]
        lon, lat = feature["geometry"]["coordinates"]
        label = _label(props)
        if props.get("countrycode") != "US" or not label or label in seen:
            continue
        seen.add(label)
        places.append({"label": label, "lon": round(lon, 5), "lat": round(lat, 5)})
    cache.set(key, places[:6], CACHE_SECONDS)
    return places[:6]
