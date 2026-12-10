"""Download single-stock option chains from OptionMetrics (Ivy DB US) via WRDS.

Needs an SMU WRDS account. Run from the repo root:
    pip install wrds
    python scripts/download_wrds.py                      # aapl msft avgo googl jpm
    python scripts/download_wrds.py aapl msft --start 2010

The first run asks for your WRDS username/password (and possibly a Duo push).
Answer "y" when it offers to create a .pgpass file so later runs skip the login.

Writes, for each ticker, the same files the backtest already reads:
    data/<ticker>/options_long.parquet   long-dated options (45-900 DTE)
    data/<ticker>/underlying.parquet     daily prices

Stock splits (AAPL 2014 & 2020, GOOGL 2022, AVGO 2024): all prices and strikes
are converted to today's share units, so a position held through a split
stays continuous. OptionMetrics data is licensed for academic use only:
it stays in data/ (git-ignored) and is never pushed to GitHub.
"""
from __future__ import annotations

import argparse
import pathlib

import numpy as np
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
DEFAULT = ["aapl", "msft", "avgo", "googl", "jpm"]


def pick_library(db) -> str:
    libs = db.list_libraries()
    for lib in ["optionm_all", "optionm"]:
        if lib in libs:
            return lib
    raise SystemExit("No OptionMetrics library found on your WRDS account "
                     "(looked for optionm_all / optionm). Ask the SMU library to enable it.")


def find_secid(db, lib: str, ticker: str) -> int:
    df = db.raw_sql(
        f"select secid, ticker, effect_date, issuer from {lib}.secnmd "
        f"where upper(ticker) = '{ticker.upper()}' order by effect_date desc"
    )
    if df.empty:
        raise SystemExit(f"{ticker.upper()} not found in {lib}.secnmd")
    row = df.iloc[0]
    print(f"  {ticker.upper()}: secid {int(row.secid)} ({row.issuer})")
    return int(row.secid)


def year_tables(db, lib: str, prefix: str) -> dict[int, str]:
    out = {}
    for t in db.list_tables(library=lib):
        if t.startswith(prefix) and t[len(prefix):].isdigit():
            out[int(t[len(prefix):])] = t
    return out


def columns(db, lib: str, table: str) -> set[str]:
    return set(db.describe_table(lib, table)["name"].str.lower())


def get_prices(db, lib: str, secid: int, start: int) -> pd.DataFrame:
    tabs = year_tables(db, lib, "secprd")
    names = [tabs[y] for y in sorted(tabs) if y >= start - 1] or ["secprd"]
    parts = []
    for t in names:
        parts.append(db.raw_sql(
            f"select date, open, high, low, close, return, cfadj from {lib}.{t} "
            f"where secid = {secid} and date >= '{start - 1}-01-01'", date_cols=["date"]))
    px = pd.concat(parts).dropna(subset=["close"]).drop_duplicates("date").sort_values("date")
    px = px[px["close"] > 0].reset_index(drop=True)
    return px


def split_factor(px: pd.DataFrame) -> pd.Series:
    """Factor that converts each day's price into today's share units.

    OptionMetrics' cfadj is a cumulative split/stock-dividend factor. Its
    direction differs between docs, so both are tried and the one that
    makes the price series continuous (smallest jump) is used.
    """
    cf = px["cfadj"].ffill().bfill().astype(float)
    a = cf / cf.iloc[-1]          # candidate 1: multiply by this
    b = cf.iloc[-1] / cf          # candidate 2
    def worst_jump(f):
        s = px["close"] * f
        return np.abs(np.log(s / s.shift(1))).max()
    return a if worst_jump(a) <= worst_jump(b) else b


def get_options(db, lib: str, secid: int, start: int) -> pd.DataFrame:
    tabs = year_tables(db, lib, "opprcd")
    years = [y for y in sorted(tabs) if y >= start]
    if not years:
        raise SystemExit("No opprcd<year> tables found")
    cols = columns(db, lib, tabs[years[-1]])
    extra = " and ss_flag = '0'" if "ss_flag" in cols else ""
    parts = []
    for y in years:
        df = db.raw_sql(
            f"select date, exdate, cp_flag, strike_price, best_bid, best_offer, delta "
            f"from {lib}.{tabs[y]} "
            f"where secid = {secid} and (exdate - date) between 45 and 900 "
            f"and delta is not null and abs(delta) >= 0.02{extra}",
            date_cols=["date", "exdate"])
        print(f"    {y}: {len(df):,} rows")
        parts.append(df)
    return pd.concat(parts, ignore_index=True)


def fix_residual_jumps(und: pd.DataFrame, opt: pd.DataFrame, limit: float = 0.40):
    """Rescale history before any one-day price jump bigger than 40%.

    Some corporate actions are not in cfadj, e.g. Google's 2014 share-class
    split (GOOG Class C created on 2014-04-03; the price halved overnight).
    No large-cap stock moves 40% in a day, so such a jump is treated as a
    missing adjustment: all earlier prices and strikes are scaled to match.
    """
    und = und.sort_values("date").reset_index(drop=True)
    for _ in range(5):
        r = np.log(und["close"] / und["close"].shift(1))
        i = r.abs().idxmax()
        if not np.isfinite(r[i]) or abs(r[i]) < limit:
            break
        ratio = und.at[i, "close"] / und.at[i - 1, "close"]
        day = und.at[i, "date"]
        print(f"  fixing unadjusted jump on {pd.Timestamp(day).date()} (x{ratio:.3f})")
        m = und["date"] < day
        und.loc[m, ["open", "high", "low", "close"]] *= ratio
        mo = opt["date"] < day
        opt.loc[mo, ["strike"]] = (opt.loc[mo, "strike"] * ratio).round(4)
        opt.loc[mo, ["bid", "ask", "mark"]] = (opt.loc[mo, ["bid", "ask", "mark"]] * ratio).astype(np.float32)
    return und, opt


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("tickers", nargs="*", default=DEFAULT)
    ap.add_argument("--start", type=int, default=2008)
    ap.add_argument("--username", default=None)
    args = ap.parse_args()

    import wrds  # imported here so the rest of the repo doesn't need it
    db = wrds.Connection(wrds_username=args.username) if args.username else wrds.Connection()
    lib = pick_library(db)
    print(f"using WRDS library: {lib}")

    for t in [x.lower() for x in args.tickers]:
        print(f"\n=== {t.upper()} ===")
        out_dir = DATA / t
        out_dir.mkdir(parents=True, exist_ok=True)
        secid = find_secid(db, lib, t)

        px = get_prices(db, lib, secid, args.start)
        f = split_factor(px).values
        und = pd.DataFrame({
            "date": px["date"].values,
            "open": px["open"].abs().values * f,
            "high": px["high"].abs().values * f,
            "low": px["low"].abs().values * f,
            "close": px["close"].values * f,
            # total-return index (dividends reinvested) for the share benchmark
            "adjusted_close": (1 + px["return"].fillna(0)).cumprod().values * px["close"].iloc[0] * f[0],
        })
        fac = pd.Series(f, index=pd.to_datetime(px["date"]).values)
        print(f"  prices: {px.date.min().date()} -> {px.date.max().date()} ({len(px):,} days)")

        opt = get_options(db, lib, secid, args.start)
        k = fac.reindex(pd.to_datetime(opt["date"])).ffill().bfill().values
        out = pd.DataFrame({
            "date": pd.to_datetime(opt["date"]).values,
            "expiration": pd.to_datetime(opt["exdate"]).values,
            "cp": np.where(opt["cp_flag"].str.upper() == "C", 1, -1).astype(np.int8),
            "strike": (opt["strike_price"].astype(float) / 1000.0 * k).round(4),
            "bid": (opt["best_bid"].astype(float) * k).astype(np.float32),
            "ask": (opt["best_offer"].astype(float) * k).astype(np.float32),
            "delta": opt["delta"].astype(np.float32),
        })
        out["mark"] = ((out["bid"] + out["ask"]) / 2).astype(np.float32)
        und, out = fix_residual_jumps(und, out)
        und.to_parquet(out_dir / "underlying.parquet", index=False)
        out.to_parquet(out_dir / "options_long.parquet", index=False)
        print(f"  options: {len(out):,} rows saved, "
              f"{out.date.min().date()} -> {out.date.max().date()}")

    db.close()
    print("\nDone. Next: python scripts/run_backtest.py --tickers " + " ".join(args.tickers))


if __name__ == "__main__":
    main()
