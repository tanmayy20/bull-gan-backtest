"""Leg definitions for the stock-replacement structures in the document.

Each leg is chosen by delta from the same expiry. `role` controls management:
  roll    - roll back to its target delta once it shows a good profit
            (the document's "skim profits by riding the wave")
  protect - the protective put: never taken for profit; if its delta decays
            below `protect_reset` it is rolled back up to its target delta
  hold    - left alone until the whole position exits
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class LegSpec:
    name: str
    cp: int          # +1 call, -1 put
    qty: int         # + long, - short (contracts)
    delta: float     # target delta (puts negative)
    role: str        # "roll" | "protect" | "hold"


STRATEGIES: dict[str, list[LegSpec]] = {
    # 1. Bullish synthetic: buy ATM call, sell ATM put
    "synthetic": [
        LegSpec("long_call", +1, +1, 0.50, "roll"),
        LegSpec("short_put", -1, -1, -0.50, "roll"),
    ],
    # 2. ZEBRA: buy 2 deep ITM calls (~75 delta), sell 1 ATM call (~50 delta)
    "zebra": [
        LegSpec("long_calls", +1, +2, 0.75, "roll"),
        LegSpec("short_call", +1, -1, 0.50, "hold"),
    ],
    # 3. Bull Gan: ITM call + protective OTM put + short ATM put
    "bull_gan": [
        LegSpec("long_call", +1, +1, 0.75, "roll"),
        LegSpec("protective_put", -1, +1, -0.20, "protect"),
        LegSpec("short_put", -1, -1, -0.50, "roll"),
    ],
    # 4. Bull Gan Cover: Bull Gan + short OTM covered call (~25 delta)
    "bull_gan_cover": [
        LegSpec("long_call", +1, +1, 0.75, "roll"),
        LegSpec("protective_put", -1, +1, -0.20, "protect"),
        LegSpec("short_put", -1, -1, -0.50, "roll"),
        LegSpec("covered_call", +1, -1, 0.25, "roll"),
    ],
}

ALL_STRATEGIES = ["stock", *STRATEGIES]

DEFAULT_PARAMS = {
    "dte_target": 365,      # pick the expiry closest to 12 months
    "dte_min": 270,         # ...but at least 9 months out
    "exit_dte": 60,         # "exit the trade when 60 DTE remaining"
    # Roll trigger: the document uses "$1,000 leg profit" on a ~$300 stock,
    # i.e. ~3.3% of the 100-share notional. Scaling it to notional keeps the
    # rule consistent when SPY trades at $110 (2010) or $680 (2025).
    "roll_profit_pct": 1000 / 30000,
    "roll_drift": 0.10,     # leg delta must have drifted >= 0.10 from target
    "protect_reset": 0.10,  # roll protective put back when |delta| < 0.10
    "stop_loss": 0.50,      # exit if 50% of entry premium is lost
    "use_stop": True,
    # Execution: fill at mid +/- spread_frac * (ask - bid).
    # 0 = mid, 0.5 = at the bid/ask. 0.25 is a realistic limit-order fill.
    "spread_frac": 0.25,
    # every leg must be within this distance of its target delta at entry
    "delta_tol": 0.15,
    "multiplier": 100,
}
