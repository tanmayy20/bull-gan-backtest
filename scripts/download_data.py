"""Download historical options + underlying data.

Source: GitHub release `data-v1` of lambdaclass/options_backtester
(mirror of philippdubach/options-data; the original CDN went offline in 2026).
Only SPY, QQQ and IWM are available there.

Usage:  python scripts/download_data.py            # qqq + spy
        python scripts/download_data.py qqq spy iwm
"""
import pathlib
import sys
import requests

BASE = "https://github.com/lambdaclass/options_backtester/releases/download/data-v1"
AVAILABLE = {"spy", "qqq", "iwm"}
TICKERS = [t.lower() for t in sys.argv[1:]] or ["qqq", "spy"]


def is_parquet(path: pathlib.Path) -> bool:
    """A real parquet file starts with the bytes PAR1 (an error page does not)."""
    try:
        with open(path, "rb") as fh:
            return fh.read(4) == b"PAR1"
    except OSError:
        return False


for t in TICKERS:
    if t not in AVAILABLE:
        print(f"skip {t}: not in this dataset (only {sorted(AVAILABLE)})")
        continue
    for kind in ["underlying", "options"]:
        out = pathlib.Path("data") / t / f"{kind}.parquet"
        out.parent.mkdir(parents=True, exist_ok=True)
        if out.exists() and is_parquet(out):
            print(f"skip {t}/{kind} (already downloaded)")
            continue
        url = f"{BASE}/{t.upper()}_{kind}.parquet"
        print(f"downloading {url} ...")
        tmp = out.with_suffix(".part")
        with requests.get(url, stream=True, timeout=60) as r:
            r.raise_for_status()
            with open(tmp, "wb") as fh:
                for chunk in r.iter_content(1 << 20):
                    fh.write(chunk)
        if not is_parquet(tmp):
            raise SystemExit(f"{url} did not return a parquet file")
        tmp.replace(out)
        print(f"  done: {out.stat().st_size / 1e6:.1f} MB")
