"""Fail-closed execution gate. The current connected IBKR flow is review-only."""
from __future__ import annotations


def live_execution_allowed(*, mode: str, ibkr_flow_type: str, tests_passed: bool,
                           paper_forward_passed: bool, kill_switch: bool) -> bool:
    return (
        mode.strip().lower() == "live"
        and ibkr_flow_type == "AUTONOMOUS"
        and tests_passed
        and paper_forward_passed
        and not kill_switch
    )
