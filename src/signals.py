"""Entry filter from the strategy document, turned into fixed rules.

The document's entry conditions:
  * stock trading above its 200-day SMA, and never a downtrending stock
    (moving averages must not slope down)
  * weekly chart trending up with higher highs and higher lows
  * RSI at an oversold level and showing signs of reversal

How each one is codified here (all parameters can be changed):
  * close > 200-day SMA, and the SMA is higher than it was 20 sessions ago
  * weekly close > 40-week SMA (~200 days), 40-week SMA rising over 4 weeks,
    and both the 26-week high and the 26-week low are above the previous
    26-week window's (higher highs and higher lows)
  * 14-day RSI dipped below `rsi_low` within the last `lookback` sessions,
    and today RSI and the close are both up on the day (the "reversal")

Note: for broad ETFs like SPY/QQQ a strict RSI < 30 inside an uptrend is rare,
so the default threshold is 40. Results with 30/35 are worth reporting too.
"""
from __future__ import annotations

import pandas as pd


def rsi(close: pd.Series, n: int = 14) -> pd.Series:
    """Wilder's RSI."""
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    rs = gain / loss
    return 100 - 100 / (1 + rs)


def weekly_uptrend(px: pd.DataFrame, ma_weeks: int = 40, window: int = 26) -> pd.Series:
    wk_close = px["close"].resample("W-FRI").last()
    wk_high = px["high"].resample("W-FRI").max()
    wk_low = px["low"].resample("W-FRI").min()
    ma = wk_close.rolling(ma_weeks).mean()
    hh = wk_high.rolling(window).max() > wk_high.rolling(window).max().shift(window)
    hl = wk_low.rolling(window).min() > wk_low.rolling(window).min().shift(window)
    ok = (wk_close > ma) & (ma > ma.shift(4)) & hh & hl
    # A week's value is known at that Friday's close; carry it forward to the
    # following days only (no look-ahead).
    return ok.astype(float).reindex(px.index, method="ffill").fillna(0).astype(bool)


def entry_signals(px: pd.DataFrame, sma_len: int = 200, rsi_len: int = 14,
                  rsi_low: float = 40, lookback: int = 10) -> pd.DataFrame:
    close = px["close"]
    sma = close.rolling(sma_len).mean()
    r = rsi(close, rsi_len)
    out = pd.DataFrame(index=px.index)
    out["above_sma200"] = close > sma
    out["sma200_rising"] = sma > sma.shift(20)
    out["weekly_uptrend"] = weekly_uptrend(px)
    out["rsi"] = r
    out["rsi_dipped"] = r.rolling(lookback).min() < rsi_low
    out["reversal"] = (r > r.shift(1)) & (close > close.shift(1))
    out["entry"] = (out["above_sma200"] & out["sma200_rising"] & out["weekly_uptrend"]
                    & out["rsi_dipped"] & out["reversal"])
    return out
