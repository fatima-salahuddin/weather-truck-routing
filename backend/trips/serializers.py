"""Checks what the browser sends before any outside service is called."""
from datetime import timedelta

from rest_framework import serializers

from .services.geo import haversine
from .services.geocoding import inside_us_bounds
from .services.planner import MAX_CORRIDOR_POINTS, local_departure
from .services.weather import now_utc

INTERVALS = (10, 25, 50)
MAX_LOAD_LB = 80_000
FURTHEST_DEPARTURE_DAYS = 12  # leaves room for a long trip inside the 16-day forecast


class PointSerializer(serializers.Serializer):
    lon = serializers.FloatField()
    lat = serializers.FloatField()

    def validate(self, data):
        if not inside_us_bounds(data["lon"], data["lat"]):
            raise serializers.ValidationError("Choose a place in the contiguous United States.")
        return data

    def to_internal_value(self, data):
        value = super().to_internal_value(data)
        return {"lon": value["lon"], "lat": value["lat"]}


class PlanSerializer(serializers.Serializer):
    origin = PointSerializer()
    destination = PointSerializer()
    departure = serializers.RegexField(
        r"^\d{4}-\d\d-\d\dT\d\d:\d\d$", error_messages={"invalid": "Enter a date and time."}
    )
    load_lb = serializers.IntegerField(min_value=1, max_value=MAX_LOAD_LB)
    interval_mi = serializers.ChoiceField(choices=INTERVALS)

    def validate(self, data):
        origin = (data["origin"]["lon"], data["origin"]["lat"])
        destination = (data["destination"]["lon"], data["destination"]["lat"])
        if haversine(origin, destination) < 5:
            raise serializers.ValidationError({"destination": "Choose a destination at least 5 miles away."})
        try:
            naive = serializers.DateTimeField(default_timezone=None).to_internal_value(data["departure"])
        except serializers.ValidationError as exc:
            raise serializers.ValidationError({"departure": "Enter a real date and time."}) from exc
        departure = local_departure(naive.replace(tzinfo=None), origin)
        now = now_utc()
        if departure < now - timedelta(minutes=30):
            raise serializers.ValidationError({"departure": "This time has already passed at the origin."})
        if departure > now + timedelta(days=FURTHEST_DEPARTURE_DAYS):
            raise serializers.ValidationError(
                {"departure": f"Forecasts allow departures up to {FURTHEST_DEPARTURE_DAYS} days ahead."}
            )
        return {**data, "origin": origin, "destination": destination, "departure": departure}


class HeatmapSerializer(serializers.Serializer):
    points = serializers.ListField(
        child=serializers.ListField(child=serializers.FloatField(), min_length=2, max_length=2),
        min_length=1,
        max_length=MAX_CORRIDOR_POINTS,
    )
    departure = serializers.DateTimeField()
    load_lb = serializers.IntegerField(min_value=1, max_value=MAX_LOAD_LB)

    def validate_points(self, points):
        if any(not (-130 <= lon <= -60 and 20 <= lat <= 55) for lon, lat in points):
            raise serializers.ValidationError("Points must be in the United States.")
        return points

    def validate_departure(self, value):
        now = now_utc()
        if not now - timedelta(hours=2) <= value <= now + timedelta(days=FURTHEST_DEPARTURE_DAYS + 1):
            raise serializers.ValidationError("Outside the forecast period.")
        return value
