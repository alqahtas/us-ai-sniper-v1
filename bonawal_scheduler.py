"""Opt-in bounded periodic research meetings; no orders and no broker access."""
import os
import threading
import time
from contextlib import contextmanager


class MeetingScheduler:
    def __init__(self, callback, lock, interval=900, max_runs=12, clock=time.monotonic):
        if not 60 <= interval <= 86400:
            raise ValueError("interval must be 60..86400 seconds")
        if not 1 <= max_runs <= 24:
            raise ValueError("max_runs must be 1..24")
        self.callback = callback
        self.lock = lock
        self.interval = interval
        self.max_runs = max_runs
        self.clock = clock
        self.stop_event = threading.Event()
        self.attempts = 0
        self.completed = 0
        self.failed = 0
        self.last_error = None
        self.next_due = clock()
        self.thread = None

    @classmethod
    def from_env(cls, callback, lock):
        if os.environ.get("BONAWAL_CONTINUOUS_RESEARCH")=="1":
            return DailyMeetingScheduler(callback, lock, int(os.getenv("BONAWAL_MEETING_INTERVAL_SECONDS", "3600")), int(os.getenv("BONAWAL_RESEARCH_DAILY_ATTEMPTS", "24")))
        return cls(callback, lock, int(os.getenv("BONAWAL_MEETING_INTERVAL_SECONDS", "900")), int(os.getenv("BONAWAL_MEETING_MAX_RUNS", "12")))

    def step(self):
        if self.stop_event.is_set() or self.attempts >= self.max_runs or self.clock() < self.next_due:
            return False
        if not self.lock.acquire(False):
            return False
        try:
            self.attempts += 1
            try:
                self.callback()
                self.completed += 1
                self.last_error = None
            except Exception as exc:
                self.failed += 1
                self.last_error = type(exc).__name__
            finally:
                # Interval starts after completion; a slow call never causes catch-up bursts.
                self.next_due = self.clock() + self.interval
        finally:
            self.lock.release()
        return True

    def _run(self):
        while not self.stop_event.is_set() and self.attempts < self.max_runs:
            self.step()
            self.stop_event.wait(min(1, max(0.05, self.next_due-self.clock())))

    def start(self):
        if self.thread is not None:
            raise RuntimeError("scheduler already started")
        self.thread = threading.Thread(target=self._run, name="bonawal-research-scheduler", daemon=True)
        self.thread.start()

    def stop(self):
        self.stop_event.set()
        if self.thread is not None and threading.current_thread() is not self.thread:
            self.thread.join(timeout=1)

    def snapshot(self):
        return dict(enabled=True, running=bool(self.thread and self.thread.is_alive()), stopped=self.stop_event.is_set(), exhausted=self.attempts>=self.max_runs, interval_seconds=self.interval, max_runs_per_process=self.max_runs, attempts=self.attempts, completed=self.completed, failed=self.failed, last_error_type=self.last_error, next_run_in_seconds=None if self.stop_event.is_set() or self.attempts>=self.max_runs else max(0, self.next_due-self.clock()))



class DailyMeetingScheduler(MeetingScheduler):
    """Continuous worker with durable UTC daily reservations, never a lifetime cap.

    The database must live on a persistent volume to survive container replacement.
    The daily budget counts attempts, not money or tokens. No trading is performed.
    """
    def __init__(self, callback, lock, interval=3600, daily_limit=24, path=None,
                 clock=time.time):
        super().__init__(callback, lock, interval, daily_limit, clock)
        self.daily_limit = daily_limit
        self.path = path or os.environ.get('BONAWAL_DB', '/tmp/bonawal.sqlite3')
        self.last_storage_error = None
        with self._db() as db:
            db.execute('INSERT OR IGNORE INTO research_scheduler_state VALUES (1,?,0)', (clock(),))

    @contextmanager
    def _db(self):
        import sqlite3
        db=sqlite3.connect(self.path, timeout=10)
        try:
            db.execute('CREATE TABLE IF NOT EXISTS research_daily_budget (day TEXT PRIMARY KEY, attempts INTEGER NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS research_scheduler_state (id INTEGER PRIMARY KEY CHECK(id=1), next_due REAL NOT NULL, consecutive_failures INTEGER NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS research_cycles (id INTEGER PRIMARY KEY, started REAL NOT NULL, finished REAL, status TEXT NOT NULL, error_type TEXT)')
            with db:
                yield db
        finally:
            db.close()

    @staticmethod
    def _day(now):
        from datetime import datetime,timezone
        return datetime.fromtimestamp(now, timezone.utc).date().isoformat()

    @staticmethod
    def _midnight_after(now):
        return (int(now)//86400+1)*86400

    def _reserve(self, now):
        # Reservation and quota increment are atomic across processes sharing DB.
        with self._db() as db:
            db.execute('BEGIN IMMEDIATE')
            due, failures=db.execute('SELECT next_due,consecutive_failures FROM research_scheduler_state WHERE id=1').fetchone()
            if now < due:
                self.next_due=due
                return None
            day=self._day(now)
            row=db.execute('SELECT attempts FROM research_daily_budget WHERE day=?',(day,)).fetchone()
            attempts=row[0] if row else 0
            if attempts >= self.daily_limit:
                self.next_due=self._midnight_after(now)
                db.execute('UPDATE research_scheduler_state SET next_due=? WHERE id=1',(self.next_due,))
                return None
            db.execute('INSERT INTO research_daily_budget(day,attempts) VALUES (?,1) ON CONFLICT(day) DO UPDATE SET attempts=attempts+1',(day,))
            cursor=db.execute("INSERT INTO research_cycles(started,status) VALUES (?,'running')",(now,))
            # Crash/restart lease prevents an immediate duplicate in-flight call.
            self.next_due=now+max(900,self.interval)
            db.execute('UPDATE research_scheduler_state SET next_due=? WHERE id=1',(self.next_due,))
            return cursor.lastrowid

    def _finish(self, cycle, error_type):
        now=self.clock()
        with self._db() as db:
            db.execute('BEGIN IMMEDIATE')
            previous=db.execute('SELECT consecutive_failures FROM research_scheduler_state WHERE id=1').fetchone()[0]
            failures=previous+1 if error_type else 0
            delay=max(self.interval,min(21600,self.interval*2**min(failures,8))) if error_type else self.interval
            self.next_due=now+delay
            db.execute('UPDATE research_scheduler_state SET next_due=?,consecutive_failures=? WHERE id=1',(self.next_due,failures))
            db.execute('UPDATE research_cycles SET finished=?,status=?,error_type=? WHERE id=?',(now,'failed' if error_type else 'completed',error_type,cycle))
        self.last_error=error_type

    def step(self):
        if self.stop_event.is_set() or not self.lock.acquire(False):
            return False
        try:
            cycle=self._reserve(self.clock())
            if cycle is None:return False
            self.attempts+=1
            try:
                self.callback()
                self.completed+=1
                error_type=None
            except Exception as exc:
                self.failed+=1
                error_type=type(exc).__name__
            self._finish(cycle,error_type)
            self.last_storage_error=None
            return True
        finally:
            self.lock.release()

    def _run(self):
        # Exhausting today's budget pauses until the next UTC day; thread survives.
        while not self.stop_event.is_set():
            try:
                self.step()
            except Exception as exc:
                # DB outage must not kill the daemon or trigger tight retries.
                self.last_storage_error=type(exc).__name__
                self.stop_event.wait(60)
                continue
            self.stop_event.wait(min(60,max(0.1,self.next_due-self.clock())))

    def snapshot(self):
        now=self.clock()
        with self._db() as db:
            due,failures=db.execute('SELECT next_due,consecutive_failures FROM research_scheduler_state WHERE id=1').fetchone()
            row=db.execute('SELECT attempts FROM research_daily_budget WHERE day=?',(self._day(now),)).fetchone()
            daily_attempts=row[0] if row else 0
            counts=dict(db.execute('SELECT status,COUNT(*) FROM research_cycles GROUP BY status').fetchall())
            last=db.execute('SELECT id,started,finished,status,error_type FROM research_cycles ORDER BY id DESC LIMIT 1').fetchone()
        exhausted=daily_attempts>=self.daily_limit
        actual_due=max(due,self._midnight_after(now)) if exhausted else due
        return dict(enabled=True,mode='continuous_daily_budget',running=bool(self.thread and self.thread.is_alive()),
                    stopped=self.stop_event.is_set(),exhausted=False,daily_budget_exhausted=exhausted,
                    interval_seconds=self.interval,max_runs_per_process=None,daily_attempt_limit=self.daily_limit,
                    budget_day_utc=self._day(now),daily_attempts=daily_attempts,
                    attempts=sum(counts.values()),completed=counts.get('completed',0),failed=counts.get('failed',0),
                    in_flight_or_interrupted=counts.get('running',0),consecutive_failures=failures,
                    last_error_type=last[4] if last else None,last_storage_error_type=self.last_storage_error,
                    next_run_at_unix=actual_due,next_run_in_seconds=None if self.stop_event.is_set() else max(0,actual_due-now),
                    last_cycle=None if last is None else dict(zip(('id','started','finished','status','error_type'),last)),
                    persistence='SQLite file; durable only with persistent mounted storage')
