import unittest
from us_sniper.markov import classify_return, fit_forecast


class MarkovTests(unittest.TestCase):
    def test_state_boundaries(self):
        self.assertEqual(classify_return(-0.002), 0)
        self.assertEqual(classify_return(-0.001), 1)
        self.assertEqual(classify_return(0.0), 2)
        self.assertEqual(classify_return(0.001), 3)
        self.assertEqual(classify_return(0.002), 4)

    def test_forecast_is_normalized_and_bounded(self):
        closes = [100.0]
        for i in range(240):
            change = (0.001 if (i % 7) in (0, 1, 2, 3) else -0.0008)
            closes.append(closes[-1] * (1 + change))
        result = fit_forecast(closes, steps=3)
        self.assertAlmostEqual(sum(result.state_probabilities), 1.0)
        self.assertGreaterEqual(result.p_up, 0.0)
        self.assertLessEqual(result.p_up, 1.0)
        self.assertGreaterEqual(result.p_down, 0.0)
        self.assertLessEqual(result.p_down, 1.0)
        self.assertEqual(result.steps, 3)

    def test_invalid_and_short_histories_fail_closed(self):
        with self.assertRaises(ValueError):
            fit_forecast([100, 101], min_transitions=30)
        with self.assertRaises(ValueError):
            fit_forecast([100, float("nan")] + [101] * 50)
        with self.assertRaises(ValueError):
            fit_forecast([100, 101] * 40, steps=0)

    def test_smoothing_prevents_zero_transition_probabilities(self):
        closes = [100.0]
        for _ in range(100):
            closes.append(closes[-1] * 1.001)
        result = fit_forecast(closes)
        self.assertTrue(all(p > 0 for p in result.state_probabilities))


if __name__ == "__main__":
    unittest.main()
