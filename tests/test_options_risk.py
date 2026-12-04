import unittest
from us_sniper.execution_guard import live_execution_allowed
from us_sniper.risk import Greeks, delta_hedge_quantity, long_option_max_loss, portfolio_greeks, size_long_option


class OptionsRiskTests(unittest.TestCase):
    def test_long_option_max_loss_includes_multiplier_and_fees(self):
        self.assertEqual(long_option_max_loss(2.50, 2, fees_per_contract=1.25), 502.5)

    def test_position_sizing_respects_risk_budget_and_cap(self):
        self.assertEqual(size_long_option(1000, 2.5, 1.25, max_contracts=10), 3)
        self.assertEqual(size_long_option(1000, 2.5, 1.25, max_contracts=2), 2)
        self.assertEqual(size_long_option(100, 2.5, 1.25), 0)

    def test_portfolio_greeks_are_scaled_by_contract_multiplier(self):
        result = portfolio_greeks([(2, Greeks(0.5, 0.01, -1.0, 2.0))])
        self.assertEqual(result, Greeks(100.0, 2.0, -200.0, 400.0))

    def test_delta_hedge_is_approximate_and_rounds_up(self):
        self.assertEqual(delta_hedge_quantity(151, -0.5), 4)
        with self.assertRaises(ValueError):
            delta_hedge_quantity(100, 0)

    def test_execution_gate_fails_closed_until_all_conditions_pass(self):
        base = dict(mode="live", ibkr_flow_type="AUTONOMOUS", tests_passed=True,
                    paper_forward_passed=True, kill_switch=False)
        self.assertTrue(live_execution_allowed(**base))
        self.assertFalse(live_execution_allowed(**{**base, "ibkr_flow_type": "REVIEW_AND_APPROVE"}))
        self.assertFalse(live_execution_allowed(**{**base, "tests_passed": False}))
        self.assertFalse(live_execution_allowed(**{**base, "paper_forward_passed": False}))
        self.assertFalse(live_execution_allowed(**{**base, "kill_switch": True}))
        self.assertFalse(live_execution_allowed(**{**base, "mode": "paper"}))


if __name__ == "__main__":
    unittest.main()
