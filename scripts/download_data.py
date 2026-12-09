"""Download options + underlying data from philippdubach/options-data."""
import pathlib
import sys
import requests

BASE = "https://static.philippdubach.com/data/options"
TICKERS = sys.argv[1:] or ["aapl", "avgo", "msft", "googl", "jpm", "qqq"]

for t in TICKERS:
    t = t.lower()
    for f in ["underlying.parquet", "options.parquet"]:
        out = pathlib.Path("data") / t / f
        out.parent.mkdir(parents=True, exist_ok=True)
        if out.exists():
            print(f"skip {t}/{f} (already downloaded)")
            continue
        print(f"downloading {t}/{f} ...")
        with requests.get(f"{BASE}/{t}/{f}", stream=True, timeout=60) as r:
            r.raise_for_status()
            tmp = out.with_suffix(".part")
            with open(tmp, "wb") as fh:
                for chunk in r.iter_content(1 << 20):
                    fh.write(chunk)
            tmp.rename(out)
        print(f"  done: {out.stat().st_size / 1e6:.0f} MB")
