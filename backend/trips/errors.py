"""Errors that are safe and useful to show to the user."""
from rest_framework.views import exception_handler as drf_exception_handler
from rest_framework.exceptions import APIException, Throttled, ValidationError


class NoRouteFound(APIException):
    status_code = 422
    default_detail = "No truck route was found between these places."


class UpstreamError(APIException):
    """A routing, weather or geocoding service failed."""

    status_code = 502
    default_detail = "A map or weather service did not respond. Please try again."


def exception_handler(exc, context):
    """Return every error as {"error": "...", "fields": {...}}."""
    response = drf_exception_handler(exc, context)
    if response is None:
        return None
    if isinstance(exc, ValidationError):
        fields = response.data if isinstance(response.data, dict) else {}
        response.data = {"error": "Please check the trip details.", "fields": fields}
    elif isinstance(exc, Throttled):
        wait = f"in {exc.wait:.0f} seconds" if exc.wait and exc.wait >= 2 else "in a moment"
        response.data = {"error": f"Too many requests in a short time. Please try again {wait}."}
    else:
        response.data = {"error": str(response.data.get("detail", exc))}
    return response
