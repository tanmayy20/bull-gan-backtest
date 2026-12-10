"""Daily backtest loop: enter, mark to market, roll, protect, exit.

Conventions
  * One position at a time, size = 1 contract set (100-share equivalent).
  * Trades are entered at the close of a signal day; fills are at
    mid +/- spread_frac * (ask - bid).
  * P&L is in dollars per 1 contract set. Returns are reported on the
    100-share notional at entry (comparable to owning the stock, since every
    structure starts at ~100 delta) and on capital at risk (max loss at entry).
  * Not modelled: early assignment of short ITM options, margin interest,
    commissions. See README for discussion.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .data_loader import OptionChain, Quote
from .strategies import DEFAULT_PARAMS, STRATEGIES, LegSpec


@dataclass
class Leg:
    spec: LegSpec
    strike: float
    entry_px: float
    mark: float
    delta: float
    quote: Quote | None = None
    stale: int = 0
    last_spot: float = float("nan")


@dataclass
class Position:
    entry_date: pd.Timestamp
    expiry: np.datetime64 | None
    legs: list[Leg]
    debit: float
    capital: float
    notional: float
    spot_entry: float
    adj_entry: float = np.nan
    realized: float = 0.0
    n_rolls: int = 0
    n_protect: int = 0
    costs: float = 0.0
    entry_delta: float = 100.0
    strikes: str = ""


class Backtester:
    def __init__(self, chain: OptionChain, px: pd.DataFrame, params: dict | None = None):
        self.chain = chain
        self.px = px
        self.p = {**DEFAULT_PARAMS, **(params or {})}
        self.M = self.p["multiplier"]

    # ---------- helpers ----------
    def _fill(self, q: Quote, side: int) -> tuple[float, float]:
        """Fill price for buying (side=+1) or selling (side=-1); returns (price, slippage)."""
        spread = max(q.ask - q.bid, 0.0)
        price = max(q.mid + side * self.p["spread_frac"] * spread, 0.0)
        return price, abs(price - q.mid)

    def _max_loss(self, legs: list[Leg], debit: float, spot: float) -> float:
        S = np.linspace(0, 3 * spot, 3001)
        payoff = -debit + sum(
            l.spec.qty * self.M * np.maximum(l.spec.cp * (S - l.strike), 0.0) for l in legs
        )
        return max(-payoff.min(), 1.0)

    def _open(self, specs: list[LegSpec], day, spot: float) -> Position | None:
        p = self.p
        exp = self.chain.pick_expiry(day, p["dte_target"], p["dte_min"])
        if exp is None:
            return None
        legs, debit, cost = [], 0.0, 0.0
        for s in specs:
            q = self.chain.select(day, exp, s.cp, s.delta, spot)
            # skip the day if no strike is close enough to the target delta
            # (thin chains, e.g. AVGO 2013, can't build the structure properly)
            if q is None or abs(q.delta - s.delta) > p["delta_tol"]:
                return None
            price, slip = self._fill(q, np.sign(s.qty))
            legs.append(Leg(s, q.strike, price, q.mid, q.delta, q, last_spot=spot))
            debit += s.qty * price * self.M
            cost += slip * abs(s.qty) * self.M
        pos = Position(
            entry_date=day, expiry=exp, legs=legs, debit=debit,
            capital=self._max_loss(legs, debit, spot), notional=spot * self.M,
            spot_entry=spot, costs=cost,
            entry_delta=sum(l.spec.qty * l.delta for l in legs) * 100,
            strikes=" ".join(f"{l.spec.qty:+d}{'C' if l.spec.cp > 0 else 'P'}{l.strike:g}" for l in legs),
        )
        return pos

    def _close_leg(self, pos: Position, leg: Leg) -> None:
        q = leg.quote or Quote(leg.strike, leg.mark, leg.mark, leg.mark, leg.delta)
        price, slip = self._fill(q, -int(np.sign(leg.spec.qty)))
        pos.realized += leg.spec.qty * (price - leg.entry_px) * self.M
        pos.costs += slip * abs(leg.spec.qty) * self.M

    def _replace_leg(self, pos: Position, i: int, day, spot: float) -> bool:
        leg = pos.legs[i]
        s = leg.spec
        q = self.chain.select(day, pos.expiry, s.cp, s.delta, spot)
        if (q is None or np.isclose(q.strike, leg.strike)
                or abs(q.delta - s.delta) > self.p["delta_tol"]):
            return False
        self._close_leg(pos, leg)
        price, slip = self._fill(q, int(np.sign(s.qty)))
        pos.costs += slip * abs(s.qty) * self.M
        pos.legs[i] = Leg(s, q.strike, price, q.mid, q.delta, q, last_spot=spot)
        return True

    def _unrealized(self, pos: Position) -> float:
        return sum(l.spec.qty * (l.mark - l.entry_px) * self.M for l in pos.legs)

    # ---------- main loop ----------
    def run(self, strategy: str, entries: pd.Series) -> dict[str, pd.DataFrame]:
        p, M = self.p, self.M
        is_stock = strategy == "stock"
        specs = None if is_stock else STRATEGIES[strategy]
        days = [d for d in pd.DatetimeIndex(self.chain.days) if d in self.px.index]
        entries = entries.reindex(days).fillna(False)

        pos: Position | None = None
        closed_pnl = 0.0
        prev_equity = 0.0
        daily, trades, events = [], [], []

        def close_position(day, reason, spot):
            nonlocal pos, closed_pnl
            if is_stock:
                adj = self.px.at[day, "adjusted_close"]
                pos.realized = pos.notional * (adj / pos.adj_entry - 1)
            else:
                for leg in pos.legs:
                    self._close_leg(pos, leg)
            pnl = pos.realized
            closed_pnl += pnl
            trades.append({
                "entry_date": pos.entry_date, "exit_date": day, "reason": reason,
                "expiry": pd.Timestamp(pos.expiry) if pos.expiry is not None else pd.NaT,
                "spot_entry": pos.spot_entry, "spot_exit": spot,
                "strikes": pos.strikes, "entry_delta": round(pos.entry_delta, 1),
                "debit": round(pos.debit, 2), "capital_at_risk": round(pos.capital, 2),
                "notional": round(pos.notional, 2), "pnl": round(pnl, 2),
                "ret_on_notional": pnl / pos.notional, "ret_on_capital": pnl / pos.capital,
                "stock_ret": spot / pos.spot_entry - 1,
                "rolls": pos.n_rolls, "protect_resets": pos.n_protect,
                "costs": round(pos.costs, 2), "days_held": (day - pos.entry_date).days,
            })
            events.append({"date": day, "action": f"close ({reason})", "detail": "", "pnl": round(pnl, 2)})
            pos = None

        last = days[-1]
        for day in days:
            spot = self.px.at[day, "close"]
            denom = pos.notional if pos is not None else 0.0
            exited_today = False

            if pos is not None:
                if is_stock:
                    adj = self.px.at[day, "adjusted_close"]
                    open_pnl = pos.notional * (adj / pos.adj_entry - 1)
                    held = (day - pos.entry_date).days
                    if held >= p["dte_target"] - p["exit_dte"] or day == last:
                        close_position(day, "time" if day != last else "end", spot)
                        exited_today = True
                    elif p["use_stop"] and open_pnl <= -p["stop_loss"] * pos.notional:
                        close_position(day, "stop", spot)
                        exited_today = True
                else:
                    for leg in pos.legs:
                        q = self.chain.quote(day, pos.expiry, leg.spec.cp, leg.strike, spot)
                        leg.quote = q
                        if q is not None:
                            leg.mark, leg.delta, leg.stale = q.mid, q.delta, 0
                        else:
                            # No usable quote today: estimate the price from the
                            # last mark and the stock move, but never below
                            # intrinsic value (matters for deep-ITM legs in crashes).
                            leg.stale += 1
                            intrinsic = max(leg.spec.cp * (spot - leg.strike), 0.0)
                            est = leg.mark + leg.delta * (spot - leg.last_spot)
                            leg.mark = max(intrinsic, est, 0.0)
                            if intrinsic > 0 and leg.mark <= intrinsic * 1.001:
                                leg.delta = float(leg.spec.cp)
                        leg.last_spot = spot
                    dte = int((pos.expiry - np.datetime64(day, "D")).astype(int))
                    total = pos.realized + self._unrealized(pos)
                    base = pos.debit if pos.debit > 0 else pos.capital
                    if dte <= p["exit_dte"]:
                        close_position(day, "dte", spot); exited_today = True
                    elif day == last:
                        close_position(day, "end", spot); exited_today = True
                    elif any(l.stale > 10 for l in pos.legs):
                        close_position(day, "missing data", spot); exited_today = True
                    elif p["use_stop"] and total <= -p["stop_loss"] * base:
                        close_position(day, "stop", spot); exited_today = True
                    else:
                        for i, leg in enumerate(pos.legs):
                            if leg.quote is None:
                                continue
                            s = leg.spec
                            if s.role == "roll":
                                leg_pnl = s.qty * (leg.mark - leg.entry_px) * M
                                if (leg_pnl >= p["roll_profit_pct"] * spot * M
                                        and abs(leg.delta - s.delta) >= p["roll_drift"]):
                                    old_k = leg.strike
                                    if self._replace_leg(pos, i, day, spot):
                                        pos.n_rolls += 1
                                        events.append({"date": day, "action": "roll", "pnl": round(leg_pnl, 2),
                                                       "detail": f"{s.name} {old_k:g} -> {pos.legs[i].strike:g}"})
                            elif s.role == "protect" and abs(leg.delta) < p["protect_reset"]:
                                old_k = leg.strike
                                if self._replace_leg(pos, i, day, spot):
                                    pos.n_protect += 1
                                    events.append({"date": day, "action": "protect reset", "pnl": 0.0,
                                                   "detail": f"{s.name} {old_k:g} -> {pos.legs[i].strike:g}"})

            if pos is None and not exited_today and day != last and entries.get(day, False):
                if is_stock:
                    pos = Position(day, None, [], spot * M, spot * M, spot * M, spot,
                                   adj_entry=self.px.at[day, "adjusted_close"], strikes="100 shares")
                else:
                    pos = self._open(specs, day, spot)
                if pos is not None:
                    events.append({"date": day, "action": "open", "detail": pos.strikes, "pnl": 0.0})

            if pos is None:
                open_pnl, pos_delta = 0.0, 0.0
            elif is_stock:
                open_pnl = pos.notional * (self.px.at[day, "adjusted_close"] / pos.adj_entry - 1)
                pos_delta = 100.0
            else:
                open_pnl = pos.realized + self._unrealized(pos)
                pos_delta = sum(l.spec.qty * l.delta for l in pos.legs) * 100
            equity = closed_pnl + open_pnl
            daily.append({
                "date": day, "spot": spot, "in_position": pos is not None or exited_today,
                "equity": equity, "pnl": equity - prev_equity,
                "ret": (equity - prev_equity) / denom if denom else 0.0,
                "position_delta": pos_delta,
            })
            prev_equity = equity

        return {
            "daily": pd.DataFrame(daily).set_index("date"),
            "trades": pd.DataFrame(trades),
            "events": pd.DataFrame(events),
        }
