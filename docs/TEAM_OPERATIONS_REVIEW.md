# BoNawal platform audit — 14 December 2026 Riyadh

## Verified source

- Repository: alqahtas/us-ai-sniper-v1.
- Branch: feat/bonawal-spx-telegram-reports.
- Current head: 3a84d8b76179e8d707058cb97027274dacf4c63a, authored 10 December 2026 13:24:26 UTC.
- Connector Actions API reports verify, Fibonacci H1 M15 offline tests and QUANT SPX offline validation completed successfully for this SHA at 10 December 2026 13:24:33 UTC.
- These are repository/CI observations, not proof of the deployed Northflank build or present service health.

## Existing runtime behavior

`Dockerfile.app` launches `bonawal_app.py`. A POST to `/meeting` makes one Unusual Whales SPX flow-per-strike request, selects the top 12 aggregate strikes, then makes 10 sequential OpenAI Responses calls. Those roles do not independently fetch candles, news, prices, or trade history. The developer role proposes changes but does not execute code. The trader role does not submit orders. One optional startup meeting is controlled by BONAWAL_STARTUP_MEETING=1. There is no periodic scheduler, worker queue, ongoing independent research, or automatic backtest worker in this app.

`/health` reports process health and research-only mode. It does not verify sources, freshness, completed work, or worker health. Existing report persistence defaults to `/tmp/bonawal.sqlite3`; a persistent volume plus BONAWAL_DB is needed to retain results across container recreation.

The separate root `Dockerfile` launches `us_sniper.main`. That scanner has an interval loop (default 60 seconds), requires an authenticated reachable IBKR endpoint, writes results/latest.json, and keeps execution disabled. It is a separate service definition from the meeting app. The repository does not demonstrate that both services are deployed.

## Implemented locally in this directory

- Added `bonawal_status.py`, a SQLite record of actual per-role waiting, running, completed, failed and blocked state.
- Instrumented source collection plus model roles. A failed dependency blocks downstream waiting roles. Failure records retain exception class only.
- Added authenticated GET `/team/status`. It reports role timestamps, age, stale flag and stalled runners. It truthfully declares `scheduler_enabled=false` and `execution_enabled=false`.
- Updated the local Dockerfile.app COPY list to include the status module.
- Added a status button to the existing Arabic page using its existing token input; it displays actual role states, record age, stale warnings and scheduler counts.
- Added an opt-in bounded scheduler via BONAWAL_SCHEDULED_MEETINGS=1. Default off. Default interval 900 seconds, max 12 attempts per process; valid interval 60..86400 seconds, max runs 1..24. Each scheduled meeting makes at most one flow request plus 10 model calls. Failures consume budget, manual and scheduled meetings share one nonblocking lock, slow jobs do not trigger catch-up bursts, and enabling periodic scheduling suppresses duplicate startup meetings. The budget resets on process recreation and is not a monthly spend cap.
- No background scheduler or external calls were started. No deployment, commit, push, trading or paid provider call was performed by this audit.

## Validation

Fourteen standard-library tests passed. They cover persisted role completion, provider failure, downstream blocking, empty model output, sanitized failure details, stale/crashed runners, and a real localhost HTTP test of 401 enforcement plus authenticated status response. `compileall` succeeded. Provider tests use synthetic fixtures and do not prove real provider access.

## Remaining concrete production work

1. Verify the actual deployed Northflank service URL, image SHA, start command, logs and mounted database path.
2. Integrate and deploy the locally tested status/scheduler changes before claiming that the public platform exposes them.
3. Move the bounded in-process scheduler to a persistent task queue for independent scheduled workers with last run, next run, input timestamp, output artifact, cost and failure records. Use deterministic data/quant jobs before optional LLM summaries.
4. Separate roles into source ingestion, technical signal calculation, historical testing, risk validation and report composition. Supply actual role-specific evidence rather than repeating a single flow sample.
5. Validate source freshness and market-session handling; no signals from frozen or historical quotes as if live.
6. Keep all execution disabled until separate demo-only verification and end-to-end tests exist.
