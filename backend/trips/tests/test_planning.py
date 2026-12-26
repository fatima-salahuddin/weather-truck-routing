from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from django.test import SimpleTestCase

from trips.errors import UpstreamError
from trips.services import geo
from trips.services.planner import build_plan, checkpoint_miles, corridor_grid, stretch_bounds, summarise
from trips.services.recommend import recommend
from trips.services.routing import Path, doubled_back_fraction, pick_distinct, shared_fraction, telling_roads
from trips.services.weather import Forecast, ForecastSet, fetch_window, get_forecasts, snap

START = datetime(2030, 1, 1, tzinfo=timezone.utc)


def forecast(wind=(0,) * 60, rain=(0,) * 60, snow=(0,) * 60):
    n = len(wind)
    return Forecast(START, {
        "wind_speed_10m": list(wind), "wind_gusts_10m": list(wind), "rain": list(rain),
        "showers": [0] * n, "snowfall": list(snow),
    })


def line(lat=40.0, end=-95.0, hours=5.0, bow=0.0):
    """A straight road west to east, bowed north by `bow` degrees in the middle."""
    coords = [(-100 + (end + 100) * i / 100, lat + bow * (1 - abs(i - 50) / 50)) for i in range(101)]
    total = geo.cumulative_miles(coords)[-1]
    return Path(coords, [0, total], [0, hours], ["I 80"], True)


def route(name, hours, miles_by_level, average):
    return {"id": name, "summary": {"hours": hours, "miles_by_level": miles_by_level, "average_risk": average}}


class ForecastTests(SimpleTestCase):
    def test_wind_is_interpolated_between_hours(self):
        self.assertAlmostEqual(forecast(wind=[10, 20, 30]).at(START + timedelta(minutes=30)).wind_mph, 15)

    def test_rain_uses_the_total_for_the_hour_being_driven(self):
        f = forecast(wind=[0] * 4, rain=[9, 0.1, 0.7, 0], snow=[0] * 4)
        self.assertEqual(f.at(START + timedelta(minutes=20)).rain_in_hr, 0.1)
        self.assertEqual(f.at(START + timedelta(hours=1)).rain_in_hr, 0.7)

    def test_the_value_judged_is_the_value_shown(self):
        """Regression: 0.098 in/hr was judged as Low but shown as 0.10, which is Moderate."""
        w = forecast(wind=[24.9, 25.0, 0], rain=[0, 0.098, 0], snow=[0, 0.1 + 0.2, 0]).at(START + timedelta(minutes=20))
        self.assertEqual((w.wind_mph, w.rain_in_hr, w.snow_in_hr), (24.9, 0.098, 0.3))
        self.assertEqual(forecast(wind=[24.9, 25.0, 0]).at(START + timedelta(minutes=40)).wind_mph, 25.0)

    def test_missing_or_out_of_range_data_is_an_error_not_safe_weather(self):
        with self.assertRaises(UpstreamError):
            forecast(wind=[None, None, None]).at(START)
        with self.assertRaises(UpstreamError):
            forecast(wind=[1, 1, 1]).at(START + timedelta(hours=5))


    def test_the_service_is_asked_about_the_road_itself(self):
        """Regression: rounding to a grid moved mountain checkpoints to a different height."""
        point = (-120.33172, 39.31871)
        with patch("trips.services.weather._fetch", return_value=[forecast(wind=[0] * 80, rain=[0] * 80, snow=[0] * 80)]) as fetch:
            get_forecasts([point], START, START + timedelta(hours=1))
        self.assertEqual(fetch.call_args.args[0], [point])

    def test_nearby_departures_share_one_fetch_window(self):
        a = fetch_window(START + timedelta(hours=1), START + timedelta(hours=20))
        b = fetch_window(START + timedelta(hours=9), START + timedelta(hours=57))
        self.assertEqual(a, b)
        long_trip = fetch_window(START, START + timedelta(hours=90))
        self.assertGreaterEqual(long_trip[1], START + timedelta(hours=92))


class CheckpointTests(SimpleTestCase):
    def test_spacing_and_destination(self):
        self.assertEqual(checkpoint_miles(105, 25), [0, 25, 50, 75, 100, 105])
        self.assertEqual(checkpoint_miles(101, 25), [0, 25, 50, 75, 101])
        self.assertEqual(checkpoint_miles(100, 25), [0, 25, 50, 75, 100])
        self.assertEqual(checkpoint_miles(8, 25), [0, 8])

    def test_stretches_cover_the_whole_route_once(self):
        self.assertEqual(stretch_bounds([0, 25, 50, 60]), [(0, 12.5), (12.5, 37.5), (37.5, 55), (55, 60)])

    def test_summary_is_weighted_by_miles(self):
        s = summarise([0, 3, 0], [(0, 25), (25, 75), (75, 100)], 2)
        self.assertEqual(s["miles_by_level"], [50, 0, 0, 50, 0])
        self.assertEqual((s["average_risk"], s["worst_level"]), (1.5, 3))


class RecommendTests(SimpleTestCase):
    def best(self, *routes):
        return recommend(list(routes))["route_id"]

    def test_brief_order(self):
        clear = [100, 0, 0, 0, 0]
        self.assertEqual(self.best(route("A", 5, [50, 0, 0, 50, 0], 1.5), route("B", 9, [0, 0, 100, 0, 0], 2)), "B")
        self.assertEqual(self.best(route("A", 5, [50, 0, 50, 0, 0], 1), route("B", 6, [20, 80, 0, 0, 0], 0.8)), "B")
        self.assertEqual(self.best(route("A", 5, [50, 50, 0, 0, 0], 0.5), route("B", 6, clear, 0)), "B")
        self.assertEqual(self.best(route("A", 5, clear, 0), route("B", 4, clear, 0)), "B")

    def test_any_no_travel_route_loses_to_a_drivable_one(self):
        self.assertEqual(self.best(route("A", 5, [95, 0, 0, 0, 5], 0.2), route("B", 8, [0, 0, 0, 100, 0], 3)), "B")

    def test_all_no_travel_advises_against_the_trip(self):
        result = recommend([route("A", 5, [50, 0, 0, 0, 50], 2), route("B", 6, [80, 0, 0, 0, 20], 0.8)])
        self.assertEqual((result["route_id"], result["travel_advised"]), ("B", False))
        self.assertIn("delayed", result["reason"])

    def test_half_a_mile_of_no_travel_is_not_rounded_away(self):
        """Regression: 0.5 rounds to 0, so the app said to take a route with a No Travel destination."""
        a = route("A", 1, [10.5, 0, 0, 0, 0.5], 0.2)
        self.assertFalse(recommend([a])["travel_advised"])
        self.assertIn("No Travel miles (1)", recommend([a])["reason"])
        both = recommend([a, route("B", 3, [0, 0, 14, 0, 0], 2)])
        self.assertEqual((both["route_id"], both["travel_advised"]), ("B", True))
        self.assertIn("1 fewer No Travel mile.", both["reason"])
        self.assertEqual(self.best(route("A", 1, [10, 0, 0, 0.4, 0], 0.1), route("B", 2, [10, 0, 0, 0, 0], 0)), "B")

    def test_caution_lists_what_is_left_on_the_best_route(self):
        caution = lambda miles: recommend([route("A", 5, miles, 1)])["caution"]
        self.assertIsNone(caution([90, 10, 0, 0, 0]))
        self.assertEqual(caution([50, 0, 40, 0, 0]), "This route still has 40 High risk miles.")
        self.assertIn("10 Severe and 40 High risk miles. Consider another", caution([0, 0, 40, 10, 0]))
        self.assertIsNone(caution([50, 0, 0, 0, 50]))  # the No Travel message already covers it

    def test_reason_states_the_trade(self):
        reason = recommend([route("A", 5, [50, 0, 0, 50, 0], 1.5), route("B", 6.5, [100, 0, 0, 0, 0], 0)])["reason"]
        self.assertIn("1 h 30 min longer than Route A", reason)
        self.assertIn("50 fewer Severe miles", reason)


class RouteChoiceTests(SimpleTestCase):
    def test_copies_and_slow_routes_are_dropped(self):
        a, copy, north = line(hours=5), line(hours=5.1), line(hours=5.5, bow=1)
        slow = line(hours=20, bow=-1)
        self.assertEqual(pick_distinct([slow, north, copy, a]), [a, north])
        self.assertGreater(shared_fraction(copy, a), 0.99)

    def test_routes_with_the_same_main_roads_are_told_apart(self):
        def on(roads, **miles):
            return Path([], [], [], roads, True, {k.replace("_", " "): v for k, v in miles.items()})

        a = on(["I 80", "I 5"], I_80=130, I_5=5)
        b = on(["I 5", "I 80"], I_80=90, I_5=5, CA_70=40, CA_99=10)
        c = on(["I 80", "I 5"], I_80=90, I_5=5, CA_99=45)
        self.assertEqual(telling_roads([a, b, c]), [None, "CA 70", "CA 99"])
        self.assertEqual(telling_roads([a, on(["I 70"], I_70=100, CA_99=20)]), [None, None])

    def test_doubling_back_is_noticed(self):
        there = line().coords
        back = Path(there + there[::-1][1:], [0, 1], [0, 1], [], True)
        self.assertGreater(doubled_back_fraction(back), 0.4)
        self.assertEqual(doubled_back_fraction(line()), 0)


class GeoTests(SimpleTestCase):
    def test_polyline6(self):
        self.assertEqual(geo.decode_polyline6("_izlhA~rlgdF"), [(-120.2, 38.5)])

    def test_simplify_keeps_shape(self):
        self.assertEqual(geo.simplify([(0, 0), (1, 0), (2, 0)]), [(0, 0), (2, 0)])
        self.assertEqual(len(geo.simplify([(0, 0), (1, 1), (2, 0)])), 3)

    def test_corridor_covers_routes_within_the_limit(self):
        grid = corridor_grid([line(), line(bow=1)])
        self.assertLessEqual(len(grid["points"]), 150)
        reach = grid["radius_mi"] + grid["step_deg"] * 69 * 0.5 + 8
        self.assertTrue(all(any(geo.haversine(p, c) < reach for c in line().coords + line(bow=1).coords) for p in grid["points"]))


class BuildPlanTests(SimpleTestCase):
    """The whole pipeline with fake routes and weather: a storm that only the direct road meets."""

    def test_storm_timing_changes_the_choice(self):
        direct, detour = line(hours=5), line(hours=6, bow=1.5)

        def weather(points, start, end):
            # 40 mph wind on the direct road's middle, but only from hour 2 to hour 3.
            stormy = [40 if h in (2, 3) else 5 for h in range(60)]
            return ForecastSet({
                snap(p, 0.05): forecast(wind=stormy if p[1] < 40.2 and -98.5 < p[0] < -96.5 else [5] * 60)
                for p in points
            }, 0.05)

        def plan(load):
            with patch("trips.services.planner.find_routes", return_value=[direct, detour]), \
                 patch("trips.services.planner.get_forecasts", side_effect=weather):
                return build_plan((-100, 40), (-95, 40), START, load, 25)

        heavy, light = plan(45_000), plan(20_000)
        self.assertEqual(heavy["recommendation"]["route_id"], "B")
        self.assertGreater(heavy["routes"][0]["summary"]["miles_by_level"][3], 0)  # load rule: Severe
        self.assertEqual(light["routes"][0]["summary"]["miles_by_level"][3], 0)
        self.assertGreater(light["routes"][0]["summary"]["miles_by_level"][2], 0)  # without it: High
        for r in heavy["routes"]:
            self.assertAlmostEqual(sum(r["summary"]["miles_by_level"]), r["summary"]["distance_mi"], delta=0.5)
