"""Quote-side exit replay. Offline only; requires externally confirmed entries."""
from dataclasses import dataclass
import math

@dataclass(frozen=True)
class Tick:
    time_ms: int
    bid: float
    ask: float

    def __post_init__(self):
        if isinstance(self.time_ms,bool) or not isinstance(self.time_ms,int) or self.time_ms < 0 or not all(math.isfinite(x) and x>0 for x in (self.bid,self.ask)) or self.ask<self.bid:
            raise ValueError('Invalid quote')

def replay(entry, later_ticks, *, side, lots, contract_size, stop_price,
           commission_roundtrip, slippage_price, target_net=20., max_hold_ms=300000):
    """Stops are price levels; costs USD only when account currency is USD.

    Fill at observed executable quote, never at a favorable fictional target.
    No intratick interpolation, margin model, order submission or profit guarantee.
    """
    if side not in (-1,1):raise ValueError('side must be LONG(+1) or SHORT(-1)')
    nums=(lots,contract_size,commission_roundtrip,slippage_price,target_net)
    if not all(math.isfinite(x) for x in nums) or min(lots,contract_size,target_net)<=0 or min(commission_roundtrip,slippage_price)<0 or isinstance(max_hold_ms,bool) or not isinstance(max_hold_ms,int) or max_hold_ms<=0:
        raise ValueError('Invalid costs, size or risk parameters')
    fill=entry.ask+slippage_price if side==1 else entry.bid-slippage_price
    if fill<=0:raise ValueError('Slippage produces invalid fill')
    entry_liquidation=entry.bid if side==1 else entry.ask
    if stop_price is not None and (not math.isfinite(stop_price) or stop_price<=0 or side*(entry_liquidation-stop_price)<=0):raise ValueError('Stop already crossed at entry executable quote')
    previous=entry.time_ms; max_gap=0
    for tick in later_ticks:
        if tick.time_ms<=previous:raise ValueError('Quotes must be strictly increasing')
        max_gap=max(max_gap,tick.time_ms-previous);previous=tick.time_ms
        quoted=tick.bid if side==1 else tick.ask
        exit_fill=quoted-side*slippage_price
        # Use the same precision for trigger and reported P/L, avoiding a missed
        # exact $20 boundary caused by binary floating-point subtraction.
        net=round(side*(exit_fill-fill)*lots*contract_size-commission_roundtrip,8)
        # Expired positions close at first available quote; gaps can exceed five minutes.
        reason='TIMEOUT' if tick.time_ms>=entry.time_ms+max_hold_ms else 'STOP' if stop_price is not None and side*(quoted-stop_price)<=0 else 'TARGET' if net>=target_net else None
        if reason:
            return dict(reason=reason,entry=fill,exit=exit_fill,net_usd=round(net,8),duration_ms=tick.time_ms-entry.time_ms,max_observed_gap_ms=max_gap,timeout_lateness_ms=max(0,tick.time_ms-entry.time_ms-max_hold_ms))
    return dict(reason='INCOMPLETE_DATA',net_usd=None,max_observed_gap_ms=max_gap)
