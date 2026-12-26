from django.test import SimpleTestCase

from trips.services.risk import Level, Weather, assess, shades


def level(wind=0.0, rain=0.0, snow=0.0, load=10_000):
    return assess(Weather(wind, rain, snow), load).level


class ThresholdTests(SimpleTestCase):
    def check(self, cases, **fixed):
        for name, value, expected in cases:
            with self.subTest(name=name, value=value):
                self.assertEqual(level(**{name: value}, **fixed), expected)

    def test_wind_bands_with_a_light_load(self):
        self.check([
            ("wind", 24.9, Level.LOW), ("wind", 25, Level.MODERATE), ("wind", 34.9, Level.MODERATE),
            ("wind", 35, Level.HIGH), ("wind", 44.9, Level.HIGH), ("wind", 45, Level.SEVERE),
            ("wind", 54.9, Level.SEVERE), ("wind", 55, Level.NO_TRAVEL),
        ])

    def test_rain_bands(self):
        self.check([
            ("rain", 0.09, Level.LOW), ("rain", 0.10, Level.MODERATE), ("rain", 0.25, Level.HIGH),
            ("rain", 0.50, Level.SEVERE), ("rain", 1.00, Level.SEVERE), ("rain", 1.01, Level.NO_TRAVEL),
        ])

    def test_snow_bands(self):
        self.check([
            ("snow", 0.49, Level.LOW), ("snow", 0.5, Level.MODERATE), ("snow", 1.0, Level.HIGH),
            ("snow", 2.0, Level.SEVERE), ("snow", 3.0, Level.SEVERE), ("snow", 3.1, Level.NO_TRAVEL),
        ])


class LoadRuleTests(SimpleTestCase):
    def test_35_to_44_mph_is_severe_only_above_40000_lb(self):
        self.assertEqual(level(wind=40, load=40_000), Level.HIGH)
        self.assertEqual(level(wind=40, load=40_001), Level.SEVERE)

    def test_45_to_54_mph_is_no_travel_only_above_30000_lb(self):
        self.assertEqual(level(wind=50, load=30_000), Level.SEVERE)
        self.assertEqual(level(wind=50, load=30_001), Level.NO_TRAVEL)

    def test_55_mph_is_no_travel_for_any_load(self):
        self.assertEqual(level(wind=55, load=1), Level.NO_TRAVEL)

    def test_load_does_not_change_moderate_wind_or_rain(self):
        self.assertEqual(level(wind=30, load=48_000), Level.MODERATE)
        self.assertEqual(level(rain=0.3, load=48_000), Level.HIGH)

    def test_worst_condition_wins_and_is_named(self):
        result = assess(Weather(wind_mph=30, rain_in_hr=0.6, snow_in_hr=0), 10_000)
        self.assertEqual((result.level, result.cause, result.load_rule), (Level.SEVERE, "rain", False))
        self.assertTrue(assess(Weather(40, 0, 0), 45_000).load_rule)


class ShadeTests(SimpleTestCase):
    def test_shade_never_disagrees_with_the_level(self):
        for load in (10_000, 35_000, 45_000):
            for tenth in range(0, 700):
                wind = tenth / 10
                shade = shades(Weather(wind, 0, 0), load)[0]
                self.assertEqual(int(shade), level(wind=wind, load=load), (wind, load))
        for hundredth in range(0, 400):
            value = hundredth / 100
            _, rain, snow = shades(Weather(0, value, value), 10_000)
            self.assertEqual(int(rain), level(rain=value))
            self.assertEqual(int(snow), level(snow=value))
