"""Charts for the README: equity curves and the Bull Gan payoff diagram.

Run after run_backtest.py:
    python scripts/make_charts.py
"""
from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "results"

COLORS = {
    "buy_and_hold": "#9aa0a6",
    "stock": "#5f6368",
    "synthetic": "#1a73e8",
    "zebra": "#f29900",
    "bull_gan": "#188038",
    "bull_gan_cover": "#a142f4",
}
LABELS = {
    "buy_and_hold": "Buy & hold (always invested)",
    "stock": "100 shares (same entries/exits)",
    "synthetic": "Bullish synthetic",
    "zebra": "ZEBRA",
    "bull_gan": "Bull Gan",
    "bull_gan_cover": "Bull Gan Cover",
}


def style(ax):
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", alpha=0.25)
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0, decimals=0))


def equity_chart(ticker: str, mode: str, tag: str, title: str):
    path = RES / f"{ticker}_{mode}{tag}_equity.csv"
    if not path.exists():
        return
    eq = pd.read_csv(path, index_col=0, parse_dates=True)
    fig, ax = plt.subplots(figsize=(10, 5.2))
    for col in ["buy_and_hold", "stock", "synthetic", "zebra", "bull_gan", "bull_gan_cover"]:
        if col in eq:
            lw = 2.6 if col == "bull_gan" else 1.4
            ax.plot(eq.index, eq[col], color=COLORS[col], lw=lw, label=LABELS[col])
    style(ax)
    ax.set_title(title, loc="left", fontsize=13, fontweight="bold")
    ax.set_ylabel("Cumulative return on 100-share notional")
    ax.legend(frameon=False, fontsize=9, loc="upper left")
    fig.tight_layout()
    out = RES / f"equity_{ticker}_{mode}{tag}.png"
    fig.savefig(out, dpi=150)
    plt.close(fig)
    print("saved", out.name)


def payoff_chart():
    """The document's AAPL example: +1C250, +1P250, -1P300, debit $52.07."""
    S = np.linspace(200, 380, 721)
    debit = 52.07
    bull_gan = (np.maximum(S - 250, 0) + np.maximum(250 - S, 0) - np.maximum(300 - S, 0) - debit) * 100
    stock = (S - 297.85) * 100
    fig, ax = plt.subplots(figsize=(10, 5.2))
    ax.axhline(0, color="#5f6368", lw=0.8)
    ax.plot(S, stock, color=COLORS["stock"], lw=1.4, ls="--", label="100 AAPL shares (bought at $297.85)")
    ax.plot(S, bull_gan, color=COLORS["bull_gan"], lw=2.6, label="Bull Gan at expiry")
    ax.axvspan(250, 300, color=COLORS["bull_gan"], alpha=0.08)
    ax.text(275, 4500, "2x exposure zone\n(loses \\$200 per \\$1 drop)", ha="center", fontsize=9)
    ax.annotate("Max loss -$10,207\n(below $250)", xy=(225, -10207), xytext=(205, -6000),
                fontsize=9, arrowprops=dict(arrowstyle="->", lw=0.8))
    ax.annotate("Break-even ~$302", xy=(302.07, 0), xytext=(315, -4500),
                fontsize=9, arrowprops=dict(arrowstyle="->", lw=0.8))
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", alpha=0.25)
    ax.yaxis.set_major_formatter(matplotlib.ticker.StrMethodFormatter("${x:,.0f}"))
    ax.set_xlabel("AAPL price at expiry")
    ax.set_ylabel("Profit / loss")
    ax.set_title("Bull Gan payoff: AAPL Jun-2027 example from the strategy document",
                 loc="left", fontsize=13, fontweight="bold")
    ax.legend(frameon=False, fontsize=9, loc="upper left")
    fig.tight_layout()
    fig.savefig(RES / "payoff_bull_gan_aapl.png", dpi=150)
    plt.close(fig)
    print("saved payoff_bull_gan_aapl.png")


def stocks_bar_chart():
    """Bull Gan vs owning the shares on each stock (always invested, no stop)."""
    path = RES / "summary_always_stocks_nostop.csv"
    if not path.exists():
        return
    d = pd.read_csv(path)
    tick = ["AAPL", "MSFT", "AVGO", "GOOGL", "JPM"]
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.4))
    panels = [("annual_return", "Annual return"), ("worst_trade_ret", "Worst single trade"),
              ("ret_on_capital", "Return on capital at risk (per trade)")]
    x = np.arange(len(tick))
    for ax, (col, title) in zip(axes, panels):
        for j, (s, lab) in enumerate([("stock", "100 shares"), ("bull_gan", "Bull Gan"),
                                      ("bull_gan_cover", "Bull Gan Cover")]):
            v = [d[(d.ticker == t) & (d.strategy == s)][col].iloc[0] for t in tick]
            ax.bar(x + (j - 1) * 0.27, v, 0.27, color=COLORS[s if s != "stock" else "stock"], label=lab)
        ax.set_xticks(x, tick)
        ax.axhline(0, color="#5f6368", lw=0.8)
        style(ax)
        ax.set_title(title, loc="left", fontsize=11, fontweight="bold")
    axes[0].legend(frameon=False, fontsize=9)
    fig.suptitle("Single stocks 2008-2025: always invested, no stop (OptionMetrics data)",
                 x=0.01, ha="left", fontsize=13, fontweight="bold")
    fig.tight_layout()
    fig.savefig(RES / "stocks_bull_gan_vs_shares.png", dpi=150)
    plt.close(fig)
    print("saved stocks_bull_gan_vs_shares.png")


if __name__ == "__main__":
    payoff_chart()
    for t in ["qqq", "spy"]:
        equity_chart(t, "signal", "", f"{t.upper()}: entry filter on, 50% stop (rules as written)")
        equity_chart(t, "always", "_nostop", f"{t.upper()}: always invested, no stop (pure structure test)")
    for t in ["aapl", "msft", "avgo", "googl", "jpm"]:
        equity_chart(t, "always", "_stocks_nostop", f"{t.upper()}: always invested, no stop (pure structure test)")
        equity_chart(t, "signal", "_stocks", f"{t.upper()}: entry filter on, 50% stop (rules as written)")
    stocks_bar_chart()
