import os
import threading
import unittest
from unittest.mock import patch, Mock
from bonawal_scheduler import MeetingScheduler
import bonawal_app as app


class SchedulerTests(unittest.TestCase):
    def setUp(self):
        self.now=[1000.0]
        self.callback=Mock()
        self.lock=threading.Lock()
        self.scheduler=MeetingScheduler(self.callback,self.lock,60,2,lambda:self.now[0])

    def test_interval_and_budget(self):
        self.assertTrue(self.scheduler.step())
        self.assertFalse(self.scheduler.step())
        self.now[0]+=60
        self.assertTrue(self.scheduler.step())
        self.now[0]+=60
        self.assertFalse(self.scheduler.step())
        self.assertEqual(2,self.callback.call_count)
        self.assertTrue(self.scheduler.snapshot()['exhausted'])

    def test_lock_busy_is_not_an_attempt(self):
        with self.lock:
            self.assertFalse(self.scheduler.step())
        self.assertEqual(0,self.scheduler.attempts)
        self.assertTrue(self.scheduler.step())

    def test_failed_attempt_uses_budget_and_releases_lock(self):
        self.callback.side_effect=TimeoutError('secret')
        self.assertTrue(self.scheduler.step())
        self.assertEqual(1,self.scheduler.failed)
        self.assertEqual('TimeoutError',self.scheduler.last_error)
        self.assertTrue(self.lock.acquire(False))
        self.lock.release()

    def test_slow_work_delays_next_run_without_catchup(self):
        self.callback.side_effect=lambda:self.now.__setitem__(0,self.now[0]+180)
        self.scheduler.step()
        self.assertEqual(1240,self.scheduler.next_due)
        self.assertFalse(self.scheduler.step())

    def test_stopped_scheduler_does_not_call(self):
        self.scheduler.stop()
        self.assertFalse(self.scheduler.step())
        self.callback.assert_not_called()

    def test_invalid_config_rejected(self):
        for interval,runs in [(59,1),(86401,1),(60,0),(60,25)]:
            with self.assertRaises(ValueError):MeetingScheduler(self.callback,self.lock,interval,runs)

    def test_app_defaults_off_and_enabled_start_is_single(self):
        with patch.object(app,'SCHEDULER',None),patch.object(app,'BACKGROUND_STARTED',False),patch.dict(os.environ,{'BONAWAL_SCHEDULED_MEETINGS':'0','BONAWAL_STARTUP_MEETING':'0'}):
            self.assertIsNone(app.start_background())
        fake=Mock()
        with patch.object(app,'SCHEDULER',None),patch.object(app,'BACKGROUND_STARTED',False),patch.dict(os.environ,{'BONAWAL_SCHEDULED_MEETINGS':'1','BONAWAL_STARTUP_MEETING':'1'}),patch.object(app.MeetingScheduler,'from_env',return_value=fake),patch.object(app.threading,'Thread') as thread:
            self.assertIs(fake,app.start_background())
            self.assertIs(fake,app.start_background())
            fake.start.assert_called_once()
            thread.assert_not_called()


if __name__=='__main__':unittest.main(verbosity=2)

