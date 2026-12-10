"""Performance statistics.

All return figures are on the 100-share notional at entry and are summed,
not compounded (the backtest always trades one contract set). That makes the
structures directly comparable with each other and with holding 100 shares.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def summarize(name: str, daily: pd.DataFrame, trades: pd.DataFrame) -> dict:
    r = daily["ret"]
    cum = r.cumsum()
    years = (daily.index[-1] - daily.index[0]).days / 365.25
    vol = r.std()
    out = {
        "strategy": name,
        "trades": len(trades),
        "win_rate": (trades["pnl"] > 0).mean() if len(trades) else np.nan,
        "total_return": cum.iloc[-1],
        "annual_return": cum.iloc[-1] / years,
        "max_drawdown": (cum - cum.cummax()).min(),
        "sharpe": r.mean() / vol * np.sqrt(252) if vol > 0 else np.nan,
        "time_in_market": daily["in_position"].mean(),
        "avg_trade_ret": trades["ret_on_notional"].mean() if len(trades) else np.nan,
        "worst_trade_ret": trades["ret_on_notional"].min() if len(trades) else np.nan,
        # summed trade returns divided by summed capital at risk, both as a
        # share of notional, so every trade counts equally whatever the price
        "ret_on_capital": (trades["ret_on_notional"].sum()
                           / (trades["capital_at_risk"] / trades["notional"]).sum()) if len(trades) else np.nan,
        "total_pnl_usd": trades["pnl"].sum() if len(trades) else 0.0,
        "stops": int((trades["reason"] == "stop").sum()) if len(trades) else 0,
        "rolls": int(trades["rolls"].sum()) if "rolls" in trades else 0,
        "costs_usd": trades["costs"].sum() if "costs" in trades else 0.0,
    }
    return out


def buy_and_hold(px: pd.DataFrame, index: pd.DatetimeIndex) -> pd.Series:
    """Daily total-return series of the underlying over the same dates."""
    adj = px["adjusted_close"].reindex(index)
    return adj.pct_change().fillna(0.0)


def crash_windows() -> dict[str, tuple[str, str]]:
    return {
        "GFC 2008": ("2008-09-01", "2009-03-31"),
        "Aug 2011": ("2011-07-15", "2011-10-31"),
        "Q4 2018": ("2018-10-01", "2018-12-31"),
        "COVID 2020": ("2020-02-15", "2020-04-30"),
        "Bear 2022": ("2022-01-01", "2022-10-31"),
        "Tariffs 2025": ("2025-02-15", "2025-05-15"),
    }
