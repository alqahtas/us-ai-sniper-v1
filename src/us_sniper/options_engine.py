"""SPX option candidate filter. Uses direction probabilities, not false option fair values."""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite

from .markov import MarkovForecast
from .risk import long_option_max_loss, size_long_option


@dataclass(frozen=True)
class OptionQuote:
    symbol: str
    expiry: str
    right: str
    strike: float
    bid: float
    ask: float
    volume: int
    open_interest: int
    delta: float
    gamma: float
    theta: float
    vega: float
    implied_volatility: float
    multiplier: int = 100
    fees_per_contract: float = 0.0
    market_data_status: str = "REALTIME"
    quote_age_seconds: float = 0.0


@dataclass(frozen=True)
class OptionCandidate:
    symbol: str
    expiry: str
    right: str
    strike: float
    entry_limit: float
    spread_pct: float
    directional_probability: float
    directional_edge: float
    max_loss_per_contract: float
    contracts_by_risk_budget: int
    delta_dollars_per_contract: float
    theta_dollars_per_day: float


def evaluate_candidate(quote: OptionQuote, forecast: MarkovForecast, *,
                       risk_budget: float, max_contracts: int = 1,
                       min_direction_probability: float = 0.62,
                       max_spread_pct: float = 0.12,
                       min_volume: int = 10, min_open_interest: int = 50) -> OptionCandidate | None:
    values = (quote.strike, quote.bid, quote.ask, quote.delta, quote.gamma,
              quote.theta, quote.vega, quote.implied_volatility, quote.fees_per_contract)
    if not all(isfinite(x) for x in values) or quote.strike <= 0 or quote.bid <= 0:
        return None
    if quote.ask < quote.bid or quote.ask <= 0 or quote.multiplier <= 0 or quote.fees_per_contract < 0:
        return None
    if quote.market_data_status != "REALTIME" or not isfinite(quote.quote_age_seconds) or not 0 <= quote.quote_age_seconds <= 30:
        return None
    if quote.right not in {"C", "P"} or quote.volume < min_volume or quote.open_interest < min_open_interest:
        return None
    midpoint = (quote.bid + quote.ask) / 2.0
    spread = (quote.ask - quote.bid) / midpoint
    if spread > max_spread_pct or not 0.0 <= min_direction_probability <= 1.0:
        return None
    probability = forecast.p_up if quote.right == "C" else forecast.p_down
    if probability < min_direction_probability:
        return None
    edge = probability - 0.5
    unit_risk = long_option_max_loss(quote.ask, 1, quote.multiplier, quote.fees_per_contract)
    quantity = size_long_option(risk_budget, quote.ask, quote.fees_per_contract,
                                quote.multiplier, max_contracts)
    if quantity < 1:
        return None
    return OptionCandidate(
        quote.symbol, quote.expiry, quote.right, quote.strike, quote.ask, spread,
        probability, edge, unit_risk, quantity,
        quote.delta * quote.multiplier, quote.theta * quote.multiplier,
    )
