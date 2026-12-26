from datetime import datetime, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.core.cache import cache
from django.test import SimpleTestCase

CHICAGO = {"lon": -87.63, "lat": 41.88}
DENVER = {"lon": -104.99, "lat": 39.74}


def body(**changes):
    leave = datetime.now(ZoneInfo("America/Chicago")) + timedelta(hours=3)
    return {"origin": CHICAGO, "destination": DENVER, "departure": leave.strftime("%Y-%m-%dT%H:%M"),
            "load_lb": 42000, "interval_mi": 25, **changes}


class PlanApiTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    def post(self, **changes):
        with patch("trips.views.build_plan", return_value={"ok": True}) as build:
            return self.client.post("/api/plans", body(**changes), "application/json"), build

    def test_departure_is_read_in_the_origins_time_zone(self):
        response, build = self.post()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(str(build.call_args.kwargs["departure"].tzinfo), "America/Chicago")

    def test_bad_input_is_explained_by_field(self):
        for field, value in [
            ("departure", "2020-01-01T08:00"), ("departure", "2099-01-01T08:00"), ("departure", "2030-13-45T08:00"),
            ("departure", "soon"), ("load_lb", 0), ("load_lb", 90_000), ("load_lb", "heavy"), ("interval_mi", 15),
            ("destination", CHICAGO), ("destination", {"lon": 67.0, "lat": 24.9}), ("origin", None),
        ]:
            with self.subTest(field=field, value=value):
                response, build = self.post(**{field: value})
                self.assertEqual(response.status_code, 400)
                self.assertIn(field, response.json()["fields"])
                build.assert_not_called()
                cache.clear()

    def test_rate_limit_is_explained_and_separate_from_the_heatmap(self):
        for _ in range(20):
            self.assertEqual(self.post()[0].status_code, 200)
        response, _ = self.post()
        self.assertEqual(response.status_code, 429)
        self.assertIn("Too many requests", response.json()["error"])
        heat = {"points": [], "departure": body()["departure"] + "Z", "load_lb": 1}
        self.assertEqual(self.client.post("/api/heatmap", heat, "application/json").status_code, 400)

    def test_heatmap_limits(self):
        for points in ([], [[0, 0]], [[-90, 40]] * 151):
            response = self.client.post(
                "/api/heatmap", {"points": points, "departure": body()["departure"] + "Z", "load_lb": 1}, "application/json"
            )
            self.assertEqual(response.status_code, 400)
