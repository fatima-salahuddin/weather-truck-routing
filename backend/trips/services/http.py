"""One shared way to call outside services: timeouts, one retry, friendly errors."""
import logging

import requests

from trips.errors import UpstreamError

logger = logging.getLogger(__name__)
HEADERS = {"User-Agent": "weather-truck-router/1.0"}


def request_json(method, url, *, service, allow_status=(), timeout=25, **kwargs):
    """Return (status, body). Statuses in allow_status are returned, not raised."""
    last_problem = "unknown"
    for _attempt in range(2):
        try:
            response = requests.request(method, url, headers=HEADERS, timeout=timeout, **kwargs)
        except requests.RequestException as exc:
            last_problem = type(exc).__name__
            continue
        if response.ok or response.status_code in allow_status:
            try:
                return response.status_code, response.json()
            except ValueError:
                last_problem = "invalid JSON"
                continue
        last_problem = f"HTTP {response.status_code}"
        if response.status_code == 429:
            logger.warning("%s rate limited us", service)
            raise UpstreamError(
                f"The {service} service is busy. Wait a minute, or choose a wider checkpoint spacing."
            )
        if response.status_code < 500:
            break
    logger.warning("%s failed: %s", service, last_problem)
    raise UpstreamError(f"The {service} service did not respond properly. Please try again.")
