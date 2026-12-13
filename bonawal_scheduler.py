"""Opt-in bounded periodic research meetings; no orders and no broker access."""
import os
import threading
import time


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
