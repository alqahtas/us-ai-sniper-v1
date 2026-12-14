import unittest
from research.gold_fast_exit.replay import Tick,replay

class Tests(unittest.TestCase):
    def run_trade(self,ticks,**changes):
        args=dict(side=1,lots=.5,contract_size=100,stop_price=99,commission_roundtrip=0,slippage_price=0)
        args.update(changes)
        return replay(Tick(0,100,100.2),ticks,**args)
    def test_buy_pays_ask_and_spread(self):
        r=self.run_trade([Tick(300000,100,100.2)])
        self.assertEqual(r['net_usd'],-10)
    def test_target_net_after_costs(self):
        r=self.run_trade([Tick(1000,100.6,100.8),Tick(2000,100.7,100.9)],commission_roundtrip=5)
        self.assertEqual(r['duration_ms'],2000);self.assertEqual(r['net_usd'],20)
    def test_short_uses_bid_then_ask(self):
        r=self.run_trade([Tick(1000,99.3,99.6)],side=-1,stop_price=101)
        self.assertEqual(r['reason'],'TARGET');self.assertEqual(r['net_usd'],20)
    def test_stop_can_lose_more_than_several_targets(self):
        r=self.run_trade([Tick(1000,98.8,99)])
        self.assertEqual(r['reason'],'STOP');self.assertEqual(r['net_usd'],-70)
    def test_timeout_closes_at_loss(self):
        r=self.run_trade([Tick(300000,99.9,100.1)])
        self.assertEqual(r['reason'],'TIMEOUT');self.assertEqual(r['net_usd'],-15)
    def test_insufficient_data_not_counted_as_win(self):
        self.assertIsNone(self.run_trade([Tick(1000,100.1,100.3)])['net_usd'])
    def test_quote_gap_discloses_late_timeout(self):
        self.assertEqual(self.run_trade([Tick(310000,100.1,100.3)])['timeout_lateness_ms'],10000)
    def test_adverse_slippage_applies_both_sides(self):
        self.assertEqual(self.run_trade([Tick(300000,100,100.2)],slippage_price=.1)['net_usd'],-20)
    def test_bad_quote_rejected(self):
        with self.assertRaises(ValueError):Tick(0,101,100)
    def test_lookback_quotes_rejected(self):
        with self.assertRaises(ValueError):self.run_trade([Tick(0,100,100.2)])
    def test_exact_twenty_dollar_target_closes_on_first_quote(self):
        r=self.run_trade([Tick(1000,100.6,100.8)],stop_price=None)
        self.assertEqual(r['reason'],'TARGET');self.assertEqual(r['net_usd'],20)
    def test_time_only_variant_does_not_invent_early_loss_exit(self):
        r=self.run_trade([Tick(1000,98.8,99),Tick(300000,99.2,99.4)],stop_price=None)
        self.assertEqual(r['reason'],'TIMEOUT');self.assertEqual(r['duration_ms'],300000)
        self.assertEqual(r['net_usd'],-50)
    def test_time_only_can_recover_before_deadline(self):
        r=self.run_trade([Tick(1000,99,99.2),Tick(290000,100.6,100.8)],stop_price=None)
        self.assertEqual(r['reason'],'TARGET');self.assertEqual(r['net_usd'],20)
    def test_target_after_deadline_is_a_late_timeout(self):
        r=self.run_trade([Tick(301000,100.6,100.8)],stop_price=None)
        self.assertEqual(r['reason'],'TIMEOUT');self.assertEqual(r['timeout_lateness_ms'],1000)
    def test_non_integer_tick_clock_rejected(self):
        for time in (float('nan'),float('inf'),1.5,True):
            with self.subTest(time=time),self.assertRaises(ValueError):Tick(time,100,100.2)
    def test_non_integer_timeout_rejected(self):
        for hold in (float('nan'),float('inf'),.5,True):
            with self.subTest(hold=hold),self.assertRaises(ValueError):self.run_trade([],max_hold_ms=hold)
    def test_long_stop_already_breached_by_bid_rejected(self):
        with self.assertRaises(ValueError):self.run_trade([],stop_price=100.1)
    def test_short_stop_already_breached_by_ask_rejected(self):
        with self.assertRaises(ValueError):self.run_trade([],side=-1,stop_price=100.1)
if __name__=='__main__':unittest.main()
