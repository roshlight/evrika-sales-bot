import unittest

from experiments.stats import compare, summarize


class FirstResponseMetricsTests(unittest.TestCase):
    def test_deadlines_include_boundary_and_use_all_assigned_participants(self):
        times = [2, 60, 60.1, 300, 301]
        one_minute = summarize("reply_within_1m", 8, {"response": 5}, times)
        five_minutes = summarize("reply_within_5m", 8, {"response": 5}, times)
        self.assertEqual(one_minute, {"value": 0.25, "numerator": 2, "denominator": 8})
        self.assertEqual(five_minutes, {"value": 0.5, "numerator": 4, "denominator": 8})
        self.assertIsNotNone(compare("reply_within_1m", one_minute, five_minutes)["confidence_high"])

    def test_p90_uses_rank_among_actual_responses(self):
        times = [50, 90, 80, 40, 100, 30, 60, 20, 70, 10]
        result = summarize("p90_response_seconds", 20, {"response": 10}, times)
        self.assertEqual(result, {"value": 90, "numerator": None, "denominator": 10})
        self.assertEqual(summarize("p90_response_seconds", 2, {}, [17])["value"], 17)
        self.assertIsNone(summarize("p90_response_seconds", 5, {}, [])["value"])
