"""Finite-state Markov regime model for SPX returns. Pure Python; no I/O."""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite

# Five states: sharp down, down, flat, up, sharp up (one-bar close-to-close return).
DEFAULT_EDGES = (-float("inf"), -0.0015, -0.0005, 0.0005, 0.0015, float("inf"))
STATE_NAMES = ("sharp_down", "down", "flat", "up", "sharp_up")


@dataclass(frozen=True)
class MarkovForecast:
    state: str
    steps: int
    state_probabilities: tuple[float, ...]
    p_up: float
    p_down: float
    observations: int


def classify_return(value: float, edges: tuple[float, ...] = DEFAULT_EDGES) -> int:
    if not isfinite(value) or len(edges) != 6:
        raise ValueError("invalid return or state edges")
    for index in range(5):
        if edges[index] <= value < edges[index + 1]:
            return index
    raise ValueError("return outside state space")


def _multiply(left: list[list[float]], right: list[list[float]]) -> list[list[float]]:
    n = len(left)
    return [[sum(left[i][k] * right[k][j] for k in range(n)) for j in range(n)] for i in range(n)]


def _power(matrix: list[list[float]], exponent: int) -> list[list[float]]:
    n = len(matrix)
    result = [[float(i == j) for j in range(n)] for i in range(n)]
    base = matrix
    while exponent:
        if exponent & 1:
            result = _multiply(result, base)
        base = _multiply(base, base)
        exponent >>= 1
    return result


def fit_forecast(closes: list[float] | tuple[float, ...], steps: int = 1,
                 alpha: float = 1.0, min_transitions: int = 30) -> MarkovForecast:
    """Fit one-step transitions from chronological closes and forecast n bars ahead.

    Laplace/Dirichlet smoothing prevents zero-probability transitions. p_up includes
    the two positive-return states; it is a directional regime probability, not
    an option fair value or a calibrated probability of profit.
    """
    if steps < 1 or alpha <= 0 or min_transitions < 1:
        raise ValueError("steps, alpha and min_transitions must be positive")
    prices = [float(x) for x in closes]
    if len(prices) < min_transitions + 2 or any(not isfinite(x) or x <= 0 for x in prices):
        raise ValueError("insufficient or invalid close history")
    returns = [b / a - 1.0 for a, b in zip(prices, prices[1:])]
    states = [classify_return(x) for x in returns]
    counts = [[alpha for _ in range(5)] for _ in range(5)]
    for current, following in zip(states, states[1:]):
        counts[current][following] += 1.0
    matrix = []
    for row in counts:
        total = sum(row)
        matrix.append([value / total for value in row])
    forecast_row = _power(matrix, steps)[states[-1]]
    p_down = sum(forecast_row[:2])
    p_up = sum(forecast_row[3:])
    return MarkovForecast(STATE_NAMES[states[-1]], steps, tuple(forecast_row),
                          p_up, p_down, len(states) - 1)
