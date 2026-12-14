import ast
import csv
from datetime import datetime,timedelta,timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch
from scripts import collect_mt5_demo as c

START=datetime(2026,12,1,tzinfo=timezone.utc)
MS=int(START.timestamp()*1000)

def tick(t,bid=100.,ask=100.2,flags=2):
    return dict(time_msc=t,time=t//1000,bid=bid,ask=ask,last=100.,volume=0,flags=flags,volume_real=0.)
def rate(t):
    return dict(time=t,open=100.,high=101.,low=99.,close=100.5,tick_volume=10,spread=20,real_volume=0)
class Fake:
    ACCOUNT_TRADE_MODE_DEMO=0;COPY_TICKS_ALL=-1;TIMEFRAME_M15=15
    def __init__(self,mode=0):
        self.account=SimpleNamespace(trade_mode=mode,login=123,name='PRIVATE USER',server='CFI-Demo',currency='USD',balance=500.,equity=500.,margin=0.,margin_free=500.,leverage=100)
        self.initialize=Mock(return_value=True);self.shutdown=Mock()
        self.terminal_info=Mock(return_value=SimpleNamespace(connected=True))
        self.account_info=Mock(side_effect=lambda:self.account)
        self.symbol_info=Mock(return_value={'name':'XAUUSD_','trade_contract_size':100.,'point':.01})
        self.copy_ticks_range=Mock(return_value=[tick(MS+1000)])
        self.copy_rates_range=Mock(return_value=[rate(MS//1000)])

class CollectorTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory();self.output=Path(self.tmp.name)/'new';self.mt5=Fake()
    def tearDown(self):self.tmp.cleanup()
    def run_collect(self,**kw):
        args=dict(terminal_path='C:/CFI/terminal64.exe',symbol='XAUUSD_',start=START,end=START+timedelta(hours=1),output=self.output);args.update(kw)
        return c.collect(self.mt5,**args)
    def test_demo_exports_safe_metadata(self):
        r=self.run_collect();self.assertEqual(r['tick_rows'],1);self.assertEqual(r['m15_rows'],1)
        self.assertEqual(r['account']['server'],'CFI-Demo');self.assertNotIn('login',r['account']);self.assertNotIn('name',r['account'])
        text=(self.output/'metadata.json').read_text();self.assertNotIn('PRIVATE USER',text);self.assertNotIn('123',text)
        self.assertFalse(r['coverage_guaranteed']);self.assertFalse(r['execution_enabled']);self.mt5.shutdown.assert_called_once()
    def test_live_rejected_before_symbol_or_history(self):
        self.mt5.account.trade_mode=2
        with self.assertRaises(c.DemoRequiredError):self.run_collect()
        self.mt5.symbol_info.assert_not_called();self.mt5.copy_ticks_range.assert_not_called();self.mt5.shutdown.assert_called_once()
        self.assertFalse(self.output.exists())
    def test_contest_rejected(self):
        self.mt5.account.trade_mode=1
        with self.assertRaises(c.DemoRequiredError):self.run_collect()
    def test_missing_mode_rejected(self):
        del self.mt5.account.trade_mode
        with self.assertRaises(c.DemoRequiredError):self.run_collect()
    def test_bool_mode_rejected(self):
        self.mt5.account.trade_mode=False
        with self.assertRaises(c.DemoRequiredError):self.run_collect()
    def test_missing_account_rejected(self):
        self.mt5.account_info.side_effect=None;self.mt5.account_info.return_value=None
        with self.assertRaises(c.DemoRequiredError):self.run_collect()
    def test_shutdown_even_on_initialize_failure(self):
        self.mt5.initialize.return_value=False
        with self.assertRaises(c.ConnectionError):self.run_collect()
        self.mt5.shutdown.assert_called_once()
    def test_disconnected_terminal_rejected(self):
        self.mt5.terminal_info.return_value.connected=False
        with self.assertRaises(c.ConnectionError):self.run_collect()
        self.mt5.account_info.assert_not_called()
    def test_naive_time_rejected_before_connection(self):
        with self.assertRaises(ValueError):self.run_collect(start=START.replace(tzinfo=None))
        self.mt5.initialize.assert_not_called()
    def test_other_timezone_converted_to_utc(self):
        start=START.astimezone(timezone(timedelta(hours=3)));self.run_collect(start=start)
        passed=self.mt5.copy_ticks_range.call_args.args[1];self.assertEqual(passed.tzinfo,timezone.utc)
    def test_halfopen_range_excludes_end(self):
        self.mt5.copy_ticks_range.return_value=[tick(MS),tick(MS+3600000)]
        r=self.run_collect();self.assertEqual(r['tick_rows'],1)
    def test_same_millisecond_distinct_quotes_preserved(self):
        self.mt5.copy_ticks_range.return_value=[tick(MS+1),tick(MS+1,100.1,100.3)]
        self.assertEqual(self.run_collect()['tick_rows'],2)
    def test_day_overlap_dedup_full_identity_only(self):
        boundary=MS+86400000
        self.mt5.copy_ticks_range.side_effect=[[tick(MS+1),tick(boundary)],[tick(boundary),tick(boundary,100.1,100.3),tick(boundary+1)]]
        self.mt5.copy_rates_range.side_effect=[[rate(MS//1000),rate(boundary//1000)],[rate(boundary//1000),rate(boundary//1000+900)]]
        r=self.run_collect(end=START+timedelta(days=2));self.assertEqual(r['tick_rows'],4);self.assertEqual(r['boundary_duplicates_removed'],1);self.assertEqual(r['m15_rows'],3)
    def test_unchanged_identical_ticks_inside_chunk_not_removed(self):
        self.mt5.copy_ticks_range.return_value=[tick(MS+1),tick(MS+1)]
        r=self.run_collect();self.assertEqual(r['tick_rows'],2);self.assertEqual(r['boundary_duplicates_removed'],0)
    def test_none_history_marked_failed(self):
        self.mt5.copy_ticks_range.return_value=None
        with self.assertRaises(c.ProviderDataError):self.run_collect()
        r=json.loads((self.output/'metadata.json').read_text());self.assertEqual(r['status'],'failed_partial_export')
        self.mt5.shutdown.assert_called_once()
    def test_empty_history_disclosed(self):
        self.mt5.copy_ticks_range.return_value=[];self.mt5.copy_rates_range.return_value=[]
        r=self.run_collect();self.assertTrue(r['empty_export']);self.assertEqual(len(r['empty_tick_chunks']),1)
    def test_invalid_bidask_counted(self):
        self.mt5.copy_ticks_range.return_value=[tick(MS+1,101,100),tick(MS+2)]
        r=self.run_collect();self.assertEqual(r['invalid_ticks'],1);self.assertEqual(r['tick_rows'],1)
    def test_decreasing_tick_times_fail(self):
        self.mt5.copy_ticks_range.return_value=[tick(MS+2),tick(MS+1)]
        with self.assertRaises(c.InvalidDataError):self.run_collect()
    def test_live_switch_during_collection_stops_rates(self):
        def data(*a):self.mt5.account.trade_mode=2;return [tick(MS+1)]
        self.mt5.copy_ticks_range.side_effect=data
        with self.assertRaises(c.DemoRequiredError):self.run_collect()
        self.mt5.copy_rates_range.assert_not_called()
    def test_demo_account_switch_rejected(self):
        def data(*a):self.mt5.account.login=456;return [tick(MS+1)]
        self.mt5.copy_ticks_range.side_effect=data
        with self.assertRaises(c.DemoRequiredError):self.run_collect()
    def test_conflicting_duplicate_bar_fails(self):
        a=rate(MS//1000);b=dict(a,close=100.4);self.mt5.copy_rates_range.return_value=[a,b]
        with self.assertRaises(c.InvalidDataError):self.run_collect()
    def test_invalid_ohlc_fails(self):
        self.mt5.copy_rates_range.return_value=[dict(rate(MS//1000),close=110.)]
        with self.assertRaises(c.InvalidDataError):self.run_collect()
    def test_m15_grid_required(self):
        self.mt5.copy_rates_range.return_value=[rate(MS//1000+1)]
        with self.assertRaises(c.InvalidDataError):self.run_collect()
    def test_m15_gap_disclosed_not_filled(self):
        self.mt5.copy_rates_range.return_value=[rate(MS//1000),rate(MS//1000+1800)]
        r=self.run_collect();self.assertEqual(r['m15_discontinuities'],1);self.assertEqual(r['m15_rows'],2)
    def test_no_order_or_login_calls_in_source(self):
        tree=ast.parse(Path(c.__file__).read_text())
        calls=[n.func.attr for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute)]
        self.assertFalse(set(calls)&{'order_send','order_check','login','positions_get','orders_get'})
        call=self.mt5.initialize
        self.run_collect();self.assertEqual(call.call_args.kwargs,{'timeout':60000})
    def test_refuses_nonempty_directory(self):
        self.output.mkdir();(self.output/'existing').write_text('preserve')
        with self.assertRaises(ValueError):self.run_collect()
        self.mt5.initialize.assert_not_called()
    def test_windows_process_guard_checks_exact_terminal_path(self):
        with patch.object(c.sys,'platform','linux'):
            with self.assertRaises(RuntimeError):c.verify_existing_windows_terminal('terminal64.exe')
    def test_windows_process_guard_accepts_already_open_exact_path(self):
        executable=Path(self.tmp.name)/'terminal64.exe';executable.touch()
        result=SimpleNamespace(stdout=json.dumps([str(executable)]))
        with patch.object(c.sys,'platform','win32'),patch.object(c.subprocess,'run',return_value=result) as run:
            c.verify_existing_windows_terminal(executable)
        self.assertEqual(run.call_args.args[0][0],'powershell.exe')
    def test_windows_process_guard_rejects_other_terminal(self):
        executable=Path(self.tmp.name)/'terminal64.exe';executable.touch()
        result=SimpleNamespace(stdout=json.dumps([str(Path(self.tmp.name)/'another.exe')]))
        with patch.object(c.sys,'platform','win32'),patch.object(c.subprocess,'run',return_value=result):
            with self.assertRaises(RuntimeError):c.verify_existing_windows_terminal(executable)

if __name__=='__main__':unittest.main()
