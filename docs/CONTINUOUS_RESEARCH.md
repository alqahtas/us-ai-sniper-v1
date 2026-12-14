# Continuous research scheduling — tested local change

Base copied from GitHub branch `feat/bonawal-spx-telegram-reports` at `51a57ec6860b90c77eb3d34197124538e06c0f59` on15 December2026. No remote writes or deployment were performed by this worker.

## Changed files

- `bonawal_scheduler.py`: retains finite legacy scheduler; adds `DailyMeetingScheduler` selected only by `BONAWAL_CONTINUOUS_RESEARCH=1`.
- `bonawal_app.py`: permits that opt-in flag to start the scheduler and renders daily budget status truthfully in the existing authenticated team UI.
- `tests/test_continuous_scheduler.py`:14 new tests.

## Activation

Set `BONAWAL_CONTINUOUS_RESEARCH=1`, `BONAWAL_RESEARCH_DAILY_ATTEMPTS=24`, `BONAWAL_MEETING_INTERVAL_SECONDS=3600`, retain `BONAWAL_DB` at the same writable SQLite file. The legacy `BONAWAL_MEETING_MAX_RUNS` is ignored only in continuous mode. Existing finite behavior remains otherwise unchanged.

The first due cycle runs immediately if the persisted next-due gate allows it. After each completed callback, the next due time is completion+interval. After24 attempts in one UTC calendar day, the worker waits for the next UTC day, rather than terminating. This cap counts attempts, not dollars, API requests or tokens; a meeting still makes up to10 sequential model calls over one shared SPX flow snapshot. Manual meetings are not subject to this scheduler quota. It does not make roles independently fetch candles/news or run backtests.

## Persistence and failure behavior

A SQLite transaction atomically reserves a daily attempt and a cycle ledger entry before callback execution. Success/failure status, exception class (never the message), failure streak and next due time persist. Failed callback attempts consume quota and use exponential backoff, capped at6 hours or the configured interval when greater. DB errors cause a60-second retry delay and do not invoke the callback. A busy application lock spends no quota. A pre-call persisted lease of at least15 minutes prevents immediate duplicate execution after a crash; its interrupted cycle is honestly listed as running/interrupted until reviewed. There is no catch-up burst.

A process restart respects the same database's counts and due time. **Container replacement without a persistent mounted volume loses that file and resets the budget/history**. The currently known deployment has no mounted volume. No new volume or paid infrastructure was provisioned here.

## Validation

38 local tests passed with all socket connections forbidden:24 existing platform tests and14 continuous scheduling tests. New coverage includes UTC rollover, restarting an exhausted scheduler, persisted due time, crash reservation, error quota/backoff, successful recovery, no calls while lock held or stopped, long callbacks without catch-up, continuous worker survival after daily quota, DB retry delay, closed SQLite handles under repeated polling, legacy default and opt-in startup. Providers are mocked; this is not a live provider or deployment test.

Run from repository root: `PYTHONPATH=. python -m unittest discover -s tests -v` or the existing `scripts/run_offline_tests.py` after merging into the repository. Authentication's32-character token requirement and all trading-disabled behavior remain unchanged.
