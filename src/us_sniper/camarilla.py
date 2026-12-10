"""Camarilla levels from a completed prior period, matching standard formulas."""
import math

def camarilla(high: float, low: float, close: float) -> dict[str, float]:
    if not all(math.isfinite(x) for x in (high, low, close)) or not 0 < low <= close <= high:
        raise ValueError("invalid prior period OHLC")
    width = (high-low)*1.1
    levels = {"P": (high+low+close)/3}
    for i, divisor in enumerate((12,6,4,2),1):
        levels[f"R{i}"] = close+width/divisor
        levels[f"S{i}"] = close-width/divisor
    levels["R5"] = high/low*close
    levels["S5"] = 2*close-levels["R5"]
    return levels
