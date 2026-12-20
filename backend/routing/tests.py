"""
Truth-table tests for the risk engine. Run with:  python manage.py test
"""
from django.test import SimpleTestCase

from . import risk


class WindRiskTests(SimpleTestCase):
    def test_boundaries(self):
        self.assertEqual(risk.wind_risk(0), risk.LOW)
        self.assertEqual(risk.wind_risk(24.9), risk.LOW)
        self.assertEqual(risk.wind_risk(25), risk.MODERATE)
        self.assertEqual(risk.wind_risk(34), risk.MODERATE)
        self.assertEqual(risk.wind_risk(35), risk.HIGH)
        self.assertEqual(risk.wind_risk(44), risk.HIGH)
        self.assertEqual(risk.wind_risk(45), risk.SEVERE)
        self.assertEqual(risk.wind_risk(54), risk.SEVERE)
        self.assertEqual(risk.wind_risk(55), risk.NO_TRAVEL)
        self.assertEqual(risk.wind_risk(80), risk.NO_TRAVEL)


class RainRiskTests(SimpleTestCase):
    def test_boundaries(self):
        self.assertEqual(risk.rain_risk(0.0), risk.LOW)
        self.assertEqual(risk.rain_risk(0.09), risk.LOW)
        self.assertEqual(risk.rain_risk(0.10), risk.MODERATE)
        self.assertEqual(risk.rain_risk(0.24), risk.MODERATE)
        self.assertEqual(risk.rain_risk(0.25), risk.HIGH)
        self.assertEqual(risk.rain_risk(0.49), risk.HIGH)
        self.assertEqual(risk.rain_risk(0.50), risk.SEVERE)
        self.assertEqual(risk.rain_risk(1.00), risk.SEVERE)
        self.assertEqual(risk.rain_risk(1.01), risk.NO_TRAVEL)


class SnowRiskTests(SimpleTestCase):
    def test_boundaries(self):
        self.assertEqual(risk.snow_risk(0.0), risk.LOW)
        self.assertEqual(risk.snow_risk(0.49), risk.LOW)
        self.assertEqual(risk.snow_risk(0.5), risk.MODERATE)
        self.assertEqual(risk.snow_risk(0.99), risk.MODERATE)
        self.assertEqual(risk.snow_risk(1.0), risk.HIGH)
        self.assertEqual(risk.snow_risk(1.99), risk.HIGH)
        self.assertEqual(risk.snow_risk(2.0), risk.SEVERE)
        self.assertEqual(risk.snow_risk(3.0), risk.SEVERE)
        self.assertEqual(risk.snow_risk(3.01), risk.NO_TRAVEL)


class LoadRuleTests(SimpleTestCase):
    def test_extreme_wind_blocks_any_load(self):
        self.assertEqual(risk.load_adjustment(60, 0), risk.NO_TRAVEL)

    def test_high_wind_heavy_load_blocks(self):
        self.assertEqual(risk.load_adjustment(50, 30_001), risk.NO_TRAVEL)
        self.assertEqual(risk.load_adjustment(50, 30_000), risk.LOW)  # not over threshold

    def test_moderate_high_wind_heavy_load_is_severe_floor(self):
        self.assertEqual(risk.load_adjustment(40, 40_001), risk.SEVERE)
        self.assertEqual(risk.load_adjustment(40, 40_000), risk.LOW)

    def test_overall_takes_max_of_condition_and_load(self):
        # Calm precip but 50mph wind + heavy load => No Travel wins.
        cr = risk.classify_checkpoint(wind_mph=50, rain_in_hr=0, snow_in_hr=0, load_lb=35_000)
        self.assertEqual(cr.level, risk.NO_TRAVEL)

    def test_worst_condition_wins(self):
        cr = risk.classify_checkpoint(wind_mph=10, rain_in_hr=0.6, snow_in_hr=0, load_lb=1000)
        self.assertEqual(cr.level, risk.SEVERE)
        self.assertEqual(cr.driver(), "rain")


class RouteScoringTests(SimpleTestCase):
    def test_recommendation_prefers_fewest_severe_then_high(self):
        route_a = [
            {"risk_level": risk.SEVERE, "segment_miles": 10},
            {"risk_level": risk.LOW, "segment_miles": 90},
        ]
        route_b = [
            {"risk_level": risk.HIGH, "segment_miles": 10},
            {"risk_level": risk.LOW, "segment_miles": 90},
        ]
        sa = risk.score_route(route_a, duration_s=3600)
        sb = risk.score_route(route_b, duration_s=7200)
        # B has 0 severe miles vs A's 10, so B wins despite being slower.
        self.assertLess(sb.sort_key(), sa.sort_key())

    def test_no_travel_route_ranked_last(self):
        clean = risk.score_route([{"risk_level": risk.HIGH, "segment_miles": 100}], 10000)
        blocked = risk.score_route([{"risk_level": risk.NO_TRAVEL, "segment_miles": 1}], 1000)
        self.assertLess(clean.sort_key(), blocked.sort_key())

    def test_tiebreak_by_duration(self):
        cps = [{"risk_level": risk.LOW, "segment_miles": 100}]
        faster = risk.score_route(cps, duration_s=3600)
        slower = risk.score_route(cps, duration_s=7200)
        self.assertLess(faster.sort_key(), slower.sort_key())
