import unittest
from us_sniper.markov import MarkovForecast
from us_sniper.options_engine import OptionQuote, evaluate_candidate


def forecast(up=0.75, down=0.20):
    return MarkovForecast("up", 3, (0.05, 0.05, 0.10, 0.40, 0.40), up, down, 100)


def quote(**changes):
    values = dict(symbol="SPX", expiry="20261211", right="C", strike=7400,
                  bid=20.0, ask=20.5, volume=1000, open_interest=5000,
                  delta=0.45, gamma=0.01, theta=-1.2, vega=2.1,
                  implied_volatility=0.18, multiplier=100, fees_per_contract=2.0)
    values.update(changes)
    return OptionQuote(**values)


class OptionsEngineTests(unittest.TestCase):
    def test_call_candidate_requires_directional_edge_and_liquidity(self):
        result = evaluate_candidate(quote(), forecast(), risk_budget=5000, max_contracts=2)
        self.assertIsNotNone(result)
        self.assertEqual(result.right, "C")
        self.assertEqual(result.contracts_by_risk_budget, 2)
        self.assertAlmostEqual(result.max_loss_per_contract, 2052.0)

    def test_put_uses_down_probability(self):
        result = evaluate_candidate(quote(right="P"), forecast(up=0.20, down=0.75),
                                    risk_budget=5000)
        self.assertIsNotNone(result)
        self.assertEqual(result.right, "P")

    def test_weak_direction_or_wide_spread_is_rejected(self):
        self.assertIsNone(evaluate_candidate(quote(), forecast(up=0.55), risk_budget=5000))
        self.assertIsNone(evaluate_candidate(quote(ask=25), forecast(), risk_budget=5000))

    def test_bad_quotes_and_thin_contracts_are_rejected(self):
        for item in (quote(bid=0), quote(ask=19), quote(volume=0),
                     quote(open_interest=0), quote(delta=float("nan"))):
            self.assertIsNone(evaluate_candidate(item, forecast(), risk_budget=5000))

    def test_frozen_delayed_and_stale_quotes_are_rejected(self):
        self.assertIsNone(evaluate_candidate(quote(market_data_status="FROZEN"), forecast(), risk_budget=5000))
        self.assertIsNone(evaluate_candidate(quote(market_data_status="DELAYED"), forecast(), risk_budget=5000))
        self.assertIsNone(evaluate_candidate(quote(quote_age_seconds=31), forecast(), risk_budget=5000))

    def test_risk_budget_must_cover_one_contract(self):
        self.assertIsNone(evaluate_candidate(quote(), forecast(), risk_budget=100))


if __name__ == "__main__":
    unittest.main()
