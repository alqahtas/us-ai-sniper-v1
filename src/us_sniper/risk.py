"""Conservative long-option risk and first-order Greek exposure helpers."""
from __future__ import annotations

from dataclasses import dataclass
from math import ceil, isfinite


@dataclass(frozen=True)
class Greeks:
    delta: float
    gamma: float
    theta: float
    vega: float


def long_option_max_loss(premium: float, quantity: int, multiplier: int = 100,
                         fees_per_contract: float = 0.0) -> float:
    if premium < 0 or quantity < 0 or multiplier <= 0 or fees_per_contract < 0:
        raise ValueError("invalid long-option risk inputs")
    if not all(isfinite(x) for x in (premium, fees_per_contract)):
        raise ValueError("non-finite premium or fees")
    return quantity * (premium * multiplier + fees_per_contract)


def size_long_option(risk_budget: float, premium: float, fees_per_contract: float,
                     multiplier: int = 100, max_contracts: int = 1) -> int:
    if risk_budget <= 0 or premium <= 0 or fees_per_contract < 0 or multiplier <= 0 or max_contracts < 1:
        raise ValueError("invalid sizing inputs")
    unit_risk = premium * multiplier + fees_per_contract
    return max(0, min(max_contracts, int(risk_budget // unit_risk)))


def portfolio_greeks(positions: list[tuple[int, Greeks]], multiplier: int = 100) -> Greeks:
    if multiplier <= 0:
        raise ValueError("multiplier must be positive")
    totals = [0.0, 0.0, 0.0, 0.0]
    for quantity, greeks in positions:
        if not all(isfinite(x) for x in (greeks.delta, greeks.gamma, greeks.theta, greeks.vega)):
            raise ValueError("non-finite Greeks")
        for i, value in enumerate((greeks.delta, greeks.gamma, greeks.theta, greeks.vega)):
            totals[i] += quantity * multiplier * value
    return Greeks(*totals)


def delta_hedge_quantity(net_delta_dollars: float, hedge_delta: float,
                         multiplier: int = 100) -> int:
    """Approximate delta-neutral hedge count; not a max-loss hedge guarantee."""
    if not isfinite(net_delta_dollars) or not isfinite(hedge_delta) or multiplier <= 0:
        raise ValueError("invalid hedge inputs")
    if hedge_delta == 0:
        raise ValueError("hedge contract has zero delta")
    return ceil(abs(net_delta_dollars) / (abs(hedge_delta) * multiplier))
