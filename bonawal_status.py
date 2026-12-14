"""Persistent evidence of role work. This records runs; it does not schedule them."""
import json
import os
import sqlite3
import time


class TeamStatus:
    def __init__(self, path=None, clock=time.time):
        self.path = path
        self.clock = clock

    def _connect(self):
        db = sqlite3.connect(self.path or os.environ.get("BONAWAL_DB", "/tmp/bonawal.sqlite3"), timeout=10)
        db.execute("CREATE TABLE IF NOT EXISTS team_status (role TEXT PRIMARY KEY, status TEXT NOT NULL, updated REAL NOT NULL, detail TEXT)")
        return db

    def _set(self, role, status, detail=None):
        with self._connect() as db:
            db.execute("INSERT OR REPLACE INTO team_status VALUES (?,?,?,?)", (role, status, self.clock(), detail))

    def begin(self, roles):
        with self._connect() as db:
            db.executemany("INSERT OR REPLACE INTO team_status VALUES (?,?,?,?)", [(role, "waiting", self.clock(), None) for role in roles])

    def started(self, role):
        self._set(role, "running")

    def failed(self, role, error_type):
        # Only a class label, never exception text, payloads or credentials.
        label = str(error_type)
        if not label.isidentifier() or len(label) > 80:
            label = "WorkerError"
        self._set(role, "failed", label)
        with self._connect() as db:
            db.execute("UPDATE team_status SET status='blocked', updated=?, detail='UpstreamFailure' WHERE status='waiting'", (self.clock(),))

    def completed(self, role):
        self._set(role, "completed")

    def snapshot(self, stale_after=900):
        now = self.clock()
        with self._connect() as db:
            rows = db.execute("SELECT role,status,updated,detail FROM team_status ORDER BY role").fetchall()
        roles = []
        for role, state, updated, detail in rows:
            age = max(0, now-updated)
            # A process crash must not leave a permanent healthy-looking runner.
            effective = "stalled" if state == "running" and age > stale_after else state
            roles.append(dict(role=role, state=effective, recorded_state=state, updated_at=updated, age_seconds=age, stale=age>stale_after, error_type=detail))
        return dict(mode="research_only", execution_enabled=False, trigger="on_request_or_startup", scheduler_enabled=False, roles=roles)

