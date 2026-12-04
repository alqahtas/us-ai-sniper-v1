# QUANT AI SNIPER — SPX Options V1

## Scope
This module adds a quantitative regime model and a conservative SPX option candidate/risk layer. It is not a profitability claim, a calibrated probability-of-profit model, or a live order router.

## Data path
1. Resolve the exact SPX index contract (CBOE index; OPT options, not SPX stock/ETF lookalikes).
2. Fetch option expirations and chain rows from IBKR. Expiration IDs must be used verbatim and trading classes must not be conflated (SPX vs SPXW).
3. Fetch quotes/Greeks/IV/volume/open interest only for a bounded candidate strike/expiry set.
4. Reject frozen/delayed/missing/crossed/stale quotes, poor liquidity, wide spreads and contracts whose max premium loss exceeds the configured risk budget.
5. Use completed SPX closes to estimate a five-state Markov transition matrix. Forecast directional regime probability over the configured number of bars.
6. Use the direction probability only as a candidate filter. It is NOT the fair value of an option and does not by itself imply positive expected option return.
7. Calculate premium-at-risk, portfolio Greeks and approximate delta hedge size. Delta hedging is first-order only and does not cap gamma/vega or expiry loss.

## Risk conventions
- Long SPX option max loss = premium × 100 multiplier × contracts + fees.
- Position size is floored to fit a per-trade cash-risk budget and contract cap.
- No naked short options, multi-leg spreads, or binary-contract complement hedge is assumed.
- A delta hedge quantity is an approximation; it is not a guarantee that worst-case loss has fallen.
- Risk limits must be set from an explicit account budget before paper testing. No default account size is inferred.

## Execution gate
Live execution is denied unless mode=live, IBKR flow is AUTONOMOUS, offline tests pass, forward paper validation passes, and the kill switch is off. The connected IBKR session inspected on 2026-12-04 reports REVIEW_AND_APPROVE, so this environment cannot autonomously submit live orders. No live-order methods are added or called in this release.

## Validation / rollout gates
1. Unit tests for Markov matrix, option filters, Greeks and sizing.
2. Historical options backtest using timestamped bid/ask/IV/Greeks (not underlying-only proxy returns).
3. Walk-forward validation with commissions, spread crossing, slippage and expiry/settlement behavior.
4. Paper forward test over a pre-agreed minimum sample; log every signal, rejected candidate, quote freshness, fill assumption, P&L and drawdown.
5. Only then re-check IBKR execution permissions and deployment credentials. A successful code build is not proof of an authenticated live market feed or a running service.

## Current IBKR inspection
- SPX index contract resolved on CBOE.
- Option parameters and a bounded SPXW chain were returned.
- The SPX index quote snapshot reported top status FROZEN and no bid/ask. This is not acceptable for a live entry; the system must fail closed until realtime quotes are available.
