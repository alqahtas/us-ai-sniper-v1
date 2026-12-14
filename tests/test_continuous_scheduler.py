import os
import socket
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock,patch
from bonawal_scheduler import MeetingScheduler,DailyMeetingScheduler
import bonawal_app as app


class SimulatedEvent:
    def __init__(self,clock,stop_after=None):self.clock=clock;self.stopped=False;self.waits=[];self.stop_after=stop_after
    def is_set(self):return self.stopped
    def set(self):self.stopped=True
    def wait(self,delay):
        self.waits.append(delay);self.clock[0]+=delay
        if self.stop_after and len(self.waits)>=self.stop_after:self.set()
        return self.stopped


class ContinuousSchedulerTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.path=str(Path(self.temp.name)/'research.sqlite')
        self.now=[86400+100.];self.callback=Mock();self.lock=threading.Lock()
    def tearDown(self):self.temp.cleanup()
    def scheduler(self,limit=2,interval=60):
        return DailyMeetingScheduler(self.callback,self.lock,interval,limit,self.path,lambda:self.now[0])
    def test_daily_quota_survives_restart_and_resumes_next_utc_day(self):
        s=self.scheduler();self.assertTrue(s.step());self.now[0]+=60;self.assertTrue(s.step())
        s=self.scheduler();self.now[0]+=60;self.assertFalse(s.step())
        self.assertTrue(s.snapshot()['daily_budget_exhausted']);self.assertFalse(s.snapshot()['exhausted'])
        self.now[0]=2*86400;self.assertTrue(s.step());self.assertEqual(1,s.snapshot()['daily_attempts'])
        self.assertEqual(3,s.snapshot()['completed'])
    def test_restart_respects_persisted_next_due(self):
        self.assertTrue(self.scheduler().step());self.assertFalse(self.scheduler().step())
        self.assertEqual(1,self.callback.call_count)
    def test_failed_attempt_consumes_quota_and_exponential_backoff(self):
        s=self.scheduler(3);self.callback.side_effect=TimeoutError('do not persist this secret')
        self.assertTrue(s.step());self.assertEqual(120,s.snapshot()['next_run_in_seconds'])
        self.now[0]+=60;self.assertFalse(s.step());self.now[0]+=60;self.assertTrue(s.step())
        snap=s.snapshot();self.assertEqual(240,snap['next_run_in_seconds']);self.assertEqual(2,snap['daily_attempts'])
        self.assertNotIn('do not persist',str(snap));self.assertEqual('TimeoutError',snap['last_cycle']['error_type'])
    def test_success_resets_backoff(self):
        s=self.scheduler(3);self.callback.side_effect=ValueError('x');s.step();self.now[0]+=120
        self.callback.side_effect=None;s.step();self.assertEqual(0,s.snapshot()['consecutive_failures'])
        self.assertEqual(60,s.snapshot()['next_run_in_seconds'])
    def test_lock_busy_does_not_spend_quota(self):
        s=self.scheduler()
        with self.lock:self.assertFalse(s.step())
        self.assertEqual(0,s.snapshot()['daily_attempts']);self.callback.assert_not_called()
    def test_crash_reservation_lease_blocks_immediate_duplicate(self):
        s=self.scheduler();self.assertIsNotNone(s._reserve(self.now[0]))
        self.assertFalse(self.scheduler().step());self.assertEqual(1,s.snapshot()['in_flight_or_interrupted'])
        self.callback.assert_not_called()
    def test_slow_cycle_does_not_catch_up(self):
        s=self.scheduler();self.callback.side_effect=lambda:self.now.__setitem__(0,self.now[0]+180)
        s.step();self.assertEqual(60,s.snapshot()['next_run_in_seconds']);self.assertFalse(s.step())
    def test_daily_cap_does_not_kill_worker_loop(self):
        self.now[0]=2*86400-30;s=self.scheduler(1);s.step()
        event=SimulatedEvent(self.now);s.stop_event=event
        def second_run():event.set()
        self.callback.side_effect=second_run;s._run()
        self.assertEqual(2,self.callback.call_count);self.assertTrue(event.waits)
        self.assertLessEqual(max(event.waits),60)
    def test_db_outage_retries_with_delay_instead_of_busy_loop(self):
        s=self.scheduler();event=SimulatedEvent(self.now,stop_after=1);s.stop_event=event
        with patch.object(s,'_reserve',side_effect=OSError('no credentials here')):s._run()
        self.assertEqual([60],event.waits);self.assertEqual('OSError',s.last_storage_error)
    def test_stop_prevents_calls(self):
        s=self.scheduler();s.stop();self.assertFalse(s.step());self.callback.assert_not_called()
    def test_factory_keeps_legacy_unless_opted_in(self):
        env={'BONAWAL_DB':self.path,'BONAWAL_MEETING_INTERVAL_SECONDS':'60','BONAWAL_MEETING_MAX_RUNS':'2'}
        with patch.dict(os.environ,env,clear=True):self.assertIs(type(MeetingScheduler.from_env(self.callback,self.lock)),MeetingScheduler)
        with patch.dict(os.environ,dict(env,BONAWAL_CONTINUOUS_RESEARCH='1',BONAWAL_RESEARCH_DAILY_ATTEMPTS='2'),clear=True):
            self.assertIsInstance(MeetingScheduler.from_env(self.callback,self.lock),DailyMeetingScheduler)
    def test_continuous_flag_alone_starts_one_background_worker(self):
        fake=Mock()
        with patch.dict(os.environ,{'BONAWAL_CONTINUOUS_RESEARCH':'1'},clear=True),patch.object(app,'BACKGROUND_STARTED',False),patch.object(app,'SCHEDULER',None),patch.object(app.MeetingScheduler,'from_env',return_value=fake):
            self.assertIs(fake,app.start_background());self.assertIs(fake,app.start_background());fake.start.assert_called_once()
    @unittest.skipUnless(os.path.isdir('/proc/self/fd'),'requires Linux file-descriptor view')
    def test_repeated_status_polling_closes_database_handles(self):
        import gc
        s=self.scheduler()
        gc.collect()
        def handles():
            result=[]
            for entry in Path('/proc/self/fd').iterdir():
                try:
                    if os.readlink(entry)==self.path:result.append(entry)
                except FileNotFoundError:pass
            return len(result)
        before=handles();enabled=gc.isenabled();gc.disable()
        try:
            for _ in range(40):s.snapshot()
            self.assertEqual(before,handles())
        finally:
            if enabled:gc.enable()
    def test_invalid_quota_fails_closed(self):
        for quota in [0,25]:
            with self.assertRaises(ValueError):self.scheduler(quota)

if __name__=='__main__':unittest.main()
