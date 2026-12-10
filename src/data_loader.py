"""Load underlying prices and option chains from the parquet files in data/.

The option files are large (SPY ~25M rows), so we read them one row group at a
time and keep only the columns and expiries the backtest needs (long-dated
options, 45-900 days to expiry). Everything is then stored as numpy arrays
sorted by date, so looking up one day's chain is a cheap array slice.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
OPT_COLS = ["date", "expiration", "strike", "type", "bid", "ask", "mark", "delta"]


def load_underlying(ticker: str) -> pd.DataFrame:
    """Daily OHLC + adjusted close, indexed by date."""
    path = DATA_DIR / ticker.lower() / "underlying.parquet"
    df = pd.read_parquet(path, columns=["date", "open", "high", "low", "close", "adjusted_close"])
    df["date"] = pd.to_datetime(df["date"]).dt.normalize()
    return df.sort_values("date").drop_duplicates("date").set_index("date")


def load_options(ticker: str, min_dte: int = 45, max_dte: int = 900) -> pd.DataFrame:
    """Read the option chain, keeping only rows with min_dte <= DTE <= max_dte."""
    path = DATA_DIR / ticker.lower() / "options.parquet"
    pf = pq.ParquetFile(path)
    parts = []
    for i in range(pf.num_row_groups):
        df = pf.read_row_group(i, columns=OPT_COLS).to_pandas()
        df["date"] = pd.to_datetime(df["date"]).dt.normalize()
        df["expiration"] = pd.to_datetime(df["expiration"]).dt.normalize()
        dte = (df["expiration"] - df["date"]).dt.days
        df = df[(dte >= min_dte) & (dte <= max_dte)]
        if df.empty:
            continue
        out = pd.DataFrame({
            "date": df["date"].values,
            "expiration": df["expiration"].values,
            "cp": np.where(df["type"].str.lower().str.startswith("c"), 1, -1).astype(np.int8),
            "strike": df["strike"].astype(np.float64).values,
            "bid": df["bid"].astype(np.float32).values,
            "ask": df["ask"].astype(np.float32).values,
            "mark": df["mark"].astype(np.float32).values,
            "delta": df["delta"].astype(np.float32).values,
        })
        parts.append(out)
    return pd.concat(parts, ignore_index=True)


@dataclass
class Quote:
    strike: float
    bid: float
    ask: float
    mid: float
    delta: float


class OptionChain:
    """Fast per-day access to an option chain.

    cp = +1 for calls, -1 for puts. Deltas follow the data's convention
    (calls positive, puts negative).
    """

    def __init__(self, df: pd.DataFrame):
        df = df.sort_values(["date", "expiration", "cp", "strike"], kind="mergesort")
        self.date = df["date"].values.astype("datetime64[D]")
        self.exp = df["expiration"].values.astype("datetime64[D]")
        self.cp = df["cp"].values
        self.strike = df["strike"].values
        self.bid = df["bid"].values.astype(np.float64)
        self.ask = df["ask"].values.astype(np.float64)
        mark = df["mark"].values.astype(np.float64)
        mid = (self.bid + self.ask) / 2
        # Use the vendor's mark when it is sensible, otherwise bid/ask midpoint.
        self.mid = np.where(np.isfinite(mark) & (mark > 0), mark, mid)
        self.delta = df["delta"].values.astype(np.float64)
        days, starts = np.unique(self.date, return_index=True)
        ends = np.append(starts[1:], len(self.date))
        self.days = days
        self._bounds = {d: (s, e) for d, s, e in zip(days, starts, ends)}

    def has(self, day) -> bool:
        return np.datetime64(day, "D") in self._bounds

    def _slice(self, day):
        return self._bounds[np.datetime64(day, "D")]

    def pick_expiry(self, day, target_dte: int, min_dte: int):
        """Expiry closest to target_dte among those at least min_dte away."""
        s, e = self._slice(day)
        exps = np.unique(self.exp[s:e])
        dte = (exps - np.datetime64(day, "D")).astype(int)
        ok = dte >= min_dte
        if not ok.any():
            return None
        exps, dte = exps[ok], dte[ok]
        return exps[np.argmin(np.abs(dte - target_dte))]

    def _rows(self, day, exp, cp):
        s, e = self._slice(day)
        m = (self.exp[s:e] == exp) & (self.cp[s:e] == cp)
        return np.nonzero(m)[0] + s

    def _quote(self, r) -> Quote:
        # Use the bid/ask midpoint once a quote has passed the checks below.
        mid = (self.bid[r] + self.ask[r]) / 2
        return Quote(self.strike[r], self.bid[r], self.ask[r], mid, self.delta[r])

    def _valid(self, rows, cp, spot: float | None):
        """Data-quality filter for quotes.

        The raw data has occasional broken quotes, e.g. QQQ 2026-03-20 470C on
        2025-04-02: bid 0, ask 85, mark 0.01 for an option worth ~$50. Using
        such a quote would book a fake loss, so a quote is rejected when:
          * bid or ask is missing/zero, or ask < bid
          * the spread is wider than 50% of the midpoint (and > $0.20)
          * the midpoint is below intrinsic value by more than half the spread
          * delta is missing or effectively zero
        Rejected contracts are treated as "no quote today" and keep their last
        good price.
        """
        bid, ask, d = self.bid[rows], self.ask[rows], self.delta[rows]
        mid = (bid + ask) / 2
        spread = ask - bid
        ok = (bid > 0) & (ask > 0) & (ask >= bid) & np.isfinite(d) & (np.abs(d) > 0.005)
        # absolute tolerances scale with the stock price, so they mean the same
        # for split-adjusted history (AAPL ~$4 in 2008) as for SPY at $600
        tick = 0.002 * spot if spot is not None else 0.20
        ok &= (spread <= np.maximum(0.5 * mid, tick))
        if spot is not None:
            intrinsic = np.maximum(cp * (spot - self.strike[rows]), 0.0)
            ok &= mid >= intrinsic - 0.5 * spread - 0.25 * tick
        return ok

    def select(self, day, exp, cp, target_delta: float, spot: float | None = None) -> Quote | None:
        """Strike whose delta is closest to target_delta (clean quotes only)."""
        rows = self._rows(day, exp, cp)
        if len(rows) == 0:
            return None
        valid = self._valid(rows, cp, spot)
        if not valid.any():
            return None
        rows = rows[valid]
        return self._quote(rows[np.argmin(np.abs(self.delta[rows] - target_delta))])

    def quote(self, day, exp, cp, strike: float, spot: float | None = None) -> Quote | None:
        """Today's clean quote for one contract, or None if missing/broken."""
        rows = self._rows(day, exp, cp)
        if len(rows) == 0:
            return None
        # small tolerance: after a split, strikes are rounded (e.g. 600/7 -> 85.71)
        hit = rows[np.abs(self.strike[rows] - strike) < 0.02]
        if len(hit) == 0 or not self._valid(hit[:1], cp, spot)[0]:
            return None
        return self._quote(hit[0])
