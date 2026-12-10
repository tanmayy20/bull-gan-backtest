"""Run every structure on each ticker and save results to results/.

Examples (from the repo root):
    python scripts/run_backtest.py                      # qqq + spy, entry signals
    python scripts/run_backtest.py --mode always        # always in the market
    python scripts/run_backtest.py --tickers spy --rsi-low 35 --spread 0.5
"""
from __future__ import annotations

import argparse
import gc
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from src.data_loader import DATA_DIR, OptionChain, load_options, load_underlying  # noqa: E402
from src.engine import Backtester  # noqa: E402
from src.metrics import buy_and_hold, summarize  # noqa: E402
from src.signals import entry_signals  # noqa: E402
from src.strategies import ALL_STRATEGIES  # noqa: E402

RESULTS = ROOT / "results"


def load_chain(ticker: str) -> OptionChain:
    """Load long-dated options, caching the filtered table for faster reruns."""
    cache = DATA_DIR / ticker / "options_long.parquet"
    if cache.exists():
        df = pd.read_parquet(cache)
    else:
        print(f"  filtering {ticker} option chain (first run only, takes a minute)...")
        df = load_options(ticker)
        df.to_parquet(cache, index=False)
    return OptionChain(df)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tickers", nargs="+", default=["qqq", "spy"])
    ap.add_argument("--strategies", nargs="+", default=ALL_STRATEGIES)
    ap.add_argument("--mode", choices=["signal", "always"], default="signal",
                    help="signal = use the document's entry filter; always = re-enter after every exit")
    ap.add_argument("--rsi-low", type=float, default=40)
    ap.add_argument("--spread", type=float, default=0.25, help="fill at mid +/- spread * (ask-bid)")
    ap.add_argument("--no-stop", action="store_true", help="disable the 50%% stop loss")
    ap.add_argument("--tag", default="", help="suffix for output file names")
    args = ap.parse_args()

    RESULTS.mkdir(exist_ok=True)
    params = {"spread_frac": args.spread, "use_stop": not args.no_stop}
    all_summaries = []

    for t in [x.lower() for x in args.tickers]:
        t0 = time.time()
        print(f"\n=== {t.upper()} ({args.mode}) ===")
        px = load_underlying(t)
        chain = load_chain(t)
        sig = entry_signals(px, rsi_low=args.rsi_low)
        entries = sig["entry"] if args.mode == "signal" else pd.Series(True, index=px.index)
        bt = Backtester(chain, px, params)

        equity, summaries = {}, []
        for s in args.strategies:
            res = bt.run(s, entries)
            d, tr = res["daily"], res["trades"]
            equity[s] = d["ret"].cumsum()
            summaries.append(summarize(s, d, tr))
            stem = f"{t}_{args.mode}{args.tag}_{s}"
            tr.to_csv(RESULTS / f"{stem}_trades.csv", index=False)
            res["events"].to_csv(RESULTS / f"{stem}_events.csv", index=False)
            d.to_csv(RESULTS / f"{stem}_daily.csv")

        idx = next(iter(equity.values())).index
        bh = buy_and_hold(px, idx)
        equity["buy_and_hold"] = bh.cumsum()
        eq = pd.DataFrame(equity)
        eq.to_csv(RESULTS / f"{t}_{args.mode}{args.tag}_equity.csv")

        summ = pd.DataFrame(summaries)
        summ.insert(0, "ticker", t.upper())
        all_summaries.append(summ)
        years = (idx[-1] - idx[0]).days / 365.25
        print(f"period {idx[0].date()} -> {idx[-1].date()}, buy & hold total return "
              f"{bh.sum():.0%} ({bh.sum() / years:.1%}/yr), entry signals: {int(entries.reindex(idx).fillna(False).sum())}")
        show = summ.drop(columns=["ticker"]).set_index("strategy")
        pct = ["win_rate", "total_return", "annual_return", "max_drawdown", "time_in_market",
               "avg_trade_ret", "worst_trade_ret", "ret_on_capital"]
        fmt = show.copy()
        for c in pct:
            fmt[c] = show[c].map(lambda v: f"{v:.1%}" if pd.notna(v) else "-")
        fmt["sharpe"] = show["sharpe"].map(lambda v: f"{v:.2f}")
        fmt["total_pnl_usd"] = show["total_pnl_usd"].map(lambda v: f"{v:,.0f}")
        fmt["costs_usd"] = show["costs_usd"].map(lambda v: f"{v:,.0f}")
        print(fmt.to_string())
        print(f"({time.time() - t0:.0f}s)")
        del chain, bt, res, d, tr  # free this ticker's option chain before the next
        gc.collect()

    pd.concat(all_summaries).to_csv(RESULTS / f"summary_{args.mode}{args.tag}.csv", index=False)


if __name__ == "__main__":
    main()
