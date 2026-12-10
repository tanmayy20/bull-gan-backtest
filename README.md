# Bull Gan Backtest

A backtest of the **Bull Gan** options strategy, a stock-replacement structure shared with me by a practitioner. It is compared with the two other stock-replacement trades from the same strategy note (Bullish Synthetic and ZEBRA) and with simply holding 100 shares.

It uses **real historical option prices** (bid/ask and delta for every strike and expiry):
- **Single stocks** (the strategy's intended use): **AAPL, MSFT, AVGO, GOOGL, JPM**, 2008 – Aug 2025, from OptionMetrics Ivy DB via WRDS
- **ETFs:** **SPY** (2008–2025) and **QQQ** (2011–2025)

---

## 1. The strategy

All legs use the same expiry, about 12 months out. Each strike is chosen by delta.

| Leg | Action | Target delta | Role |
|---|---|---|---|
| 1 | Buy deep ITM call | 0.75 | Main bullish exposure; rolled to take profit |
| 2 | Buy OTM put | −0.20 | Protection; rolled back to −0.20 if its delta decays below 0.10 |
| 3 | Sell ATM put | −0.50 | Adds delta and funds the call; rolled to take profit |
| 4 *(Bull Gan Cover only)* | Sell OTM call | 0.25 | Cushion; lowers cost and delta |

Legs 1–3 start at about 100 delta, so the position behaves like 100 shares at around a third of the capital.

**Rules taken from the note**
- **Entry:** stock above a rising 200-day SMA; weekly trend making higher highs and higher lows; RSI oversold and turning up.
- **Profit-taking:** roll a leg back to its target delta once it shows a good profit.
- **Stop:** exit if 50% of the entry premium is lost.
- **Time exit:** exit at 60 days to expiry.

### How the payoff works

![payoff](results/payoff_bull_gan_aapl.png)

Using the note's own AAPL example (+1 250C, +1 250P, −1 300P for a $52.07 debit), the payoff at expiry has three zones:

- **Above $300:** it moves 1:1 with the stock.
- **Between $250 and $300:** it moves 2:1. Here the long call and the short put both lose, so the position loses $200 for every $1 the stock falls.
- **Below $250:** the loss is capped at $10,207, about 34% of the $30k notional.

So the risk is defined, but the defined loss is large. Most of it is reached through the 2x zone.

---

## 2. Results: single stocks

### A. Pure structure test: always invested, no stop

This isolates the structure from the timing rules: each position is re-entered the day after the previous one exits.

![stocks](results/stocks_bull_gan_vs_shares.png)

| | Annual return | Max drawdown | Sharpe | Worst trade | Return on capital at risk |
|---|---|---|---|---|---|
| AAPL 100 shares | 28.0% | −74.7% | 0.87 | −45.1% | 23.5% |
| AAPL **Bull Gan** | **28.3%** | −75.9% | 0.82 | −49.2% | **66.0%** |
| AAPL Bull Gan Cover | 15.6% | −44.5% | 0.76 | −35.7% | 40.2% |
| MSFT 100 shares | 20.2% | −70.2% | 0.70 | −35.0% | 17.0% |
| MSFT **Bull Gan** | 18.5% | −64.4% | 0.62 | −34.0% | 47.0% |
| MSFT Bull Gan Cover | 10.3% | −49.4% | 0.52 | −26.8% | 28.6% |
| AVGO 100 shares | 43.4% | −57.4% | 1.02 | −6.7% | 36.5% |
| AVGO **Bull Gan** | 32.9% | −67.7% | 0.80 | −25.4% | 103.2% |
| AVGO Bull Gan Cover | 15.5% | −40.2% | 0.70 | −20.3% | 47.7% |
| GOOGL 100 shares | 16.9% | −79.3% | 0.56 | −49.4% | 14.2% |
| GOOGL **Bull Gan** | 16.8% | −75.0% | 0.55 | −40.2% | 40.3% |
| GOOGL Bull Gan Cover | 11.3% | −63.1% | 0.51 | −29.8% | 29.4% |
| JPM 100 shares | 16.1% | −84.1% | 0.48 | −19.9% | 13.5% |
| JPM **Bull Gan** | 13.8% | −82.8% | 0.37 | −29.7% | 33.6% |
| JPM Bull Gan Cover | 10.7% | −63.8% | 0.40 | −29.3% | 27.0% |
| **Average, 100 shares** | **24.9%** | **−73.1%** | 0.73 | | **20.9%** |
| **Average, Bull Gan** | **22.1%** | **−73.2%** | 0.63 | | **58.0%** |
| **Average, Bull Gan Cover** | **12.7%** | **−52.2%** | 0.58 | | **34.6%** |

### B. Rules as written: entry filter + 50% stop

| | Annual return | Max drawdown | Worst trade | Trades | Stopped out |
|---|---|---|---|---|---|
| AAPL 100 shares | 12.7% | −56.2% | −50.3% | 13 | – |
| AAPL Bull Gan | 5.2% | −96.4% | −13.8% | 25 | 19 |
| MSFT 100 shares | 9.4% | −62.5% | −37.4% | 12 | – |
| MSFT Bull Gan | 8.2% | −52.0% | −10.5% | 20 | 14 |
| AVGO 100 shares | 25.4% | −68.1% | −36.0% | 13 | – |
| AVGO Bull Gan | 13.5% | −53.8% | −11.7% | 20 | 15 |
| GOOGL 100 shares | 10.4% | −77.1% | −51.2% | 14 | – |
| GOOGL Bull Gan | 3.5% | −49.7% | −12.2% | 25 | 18 |
| JPM 100 shares | 5.1% | −65.5% | −19.5% | 12 | – |
| JPM Bull Gan | −0.3% | −73.9% | −12.6% | 23 | 19 |
| **Average, 100 shares** | **12.6%** | | | | |
| **Average, Bull Gan** | **6.0%** | | | | 85 of 113 (75%) |

![aapl](results/equity_aapl_signal_stocks.png)

Equity curves for every stock are in `results/equity_*_stocks*.png`.

---

## 3. Results: ETFs (SPY, QQQ)

| Always invested, no stop | Annual return | Max drawdown | Sharpe | Worst trade | Return on capital |
|---|---|---|---|---|---|
| QQQ 100 shares | 19.2% | −42.9% | 0.88 | −15.7% | 15.7% |
| QQQ Bull Gan | 18.2% | −45.6% | 0.89 | −34.8% | 44.5% |
| SPY 100 shares | 11.8% | −63.6% | 0.63 | −32.0% | 9.6% |
| SPY Bull Gan | 8.1% | **−36.0%** | 0.53 | −20.2% | 26.9% |

| Entry filter + 50% stop | Annual return | Max drawdown | Worst trade | Stopped out |
|---|---|---|---|---|
| QQQ 100 shares | 13.7% | −36.1% | −17.6% | – |
| QQQ Bull Gan | 9.2% | −26.5% | −7.8% | 8 of 19 |
| SPY 100 shares | 10.0% | −40.0% | −8.7% | – |
| SPY Bull Gan | 3.4% | −32.5% | −7.6% | 12 of 20 |

![qqq](results/equity_qqq_always_nostop.png)

---

## 4. Where Bull Gan beat every alternative

Each cell is Bull Gan's result. **Green (✅) means it was the best of all five strategies** (shares, Synthetic, ZEBRA, Bull Gan and Cover); otherwise the winner is shown in brackets. For drawdown and worst trade, closer to zero is better.

![wins](results/bull_gan_wins_table.png)

Bull Gan came first in **10 of 70** cells:
- **Return on capital:** best on all 7 tickers in the pure-structure test, and on MSFT under the rules as written.
- **Annual return:** best on AAPL (pure structure).
- **Sharpe:** best on QQQ (pure structure).
- **Never best on max drawdown or worst trade.** Bull Gan Cover or ZEBRA always protected better.

Its clear edge is capital efficiency, not downside protection. A text version of the table is in [`results/bull_gan_wins_table.md`](results/bull_gan_wins_table.md).

---

## 5. Findings

1. **The stock-replacement claim holds.** Across the five stocks, Bull Gan earned 22.1% a year against 24.9% for the shares, and matched them on AAPL and GOOGL. It needed far less capital: return on capital at risk averaged 58% vs 21%.
2. **On single stocks, the protective put did not reduce crash risk.** Average maximum drawdown was the same as holding the shares (−73%). In 2008, the AAPL position lost 49% while the stock fell 54%. A 20-delta one-year put on a volatile stock sits far below the price, and the 2x zone between the put strikes speeds up losses before the put starts to help. **On SPY it did help:** −36% vs −64% drawdown. Index volatility is lower, so the put sits closer to the price.
3. **The 50% stop is what limits each trade's loss, but it trades too often.** With the stop, no single-stock trade lost more than 14% of notional; the shares' worst trades lost 20–51%. But it closed 75% of trades, mostly in pullbacks that later recovered, and cut the average return from 12.6% to 6.0% a year. In this test the stop is applied mechanically, without the note's "no signs of reversal" judgement.
4. **The covered call (Bull Gan Cover) is the most defensive version.** It cut average drawdowns from −73% to −52%, but it also cut returns from 22.1% to 12.7% a year.
5. **The entry filter keeps you out of the market about half the time.** That lowers returns for every structure, including the shares.

**In one line:** Bull Gan reproduces a stock's returns with about a third of the capital, but on single stocks its "defined risk" only works with an active stop, and the mechanical 50% stop costs about half the return.

---

## 6. Method

| Item | Choice |
|---|---|
| Single-stock data | OptionMetrics Ivy DB US (WRDS): end-of-day best bid/offer and delta, 45–900 DTE. Licensed for academic use, so the data is not in this repo |
| ETF data | [philippdubach/options-data](https://github.com/philippdubach/options-data), via the [lambdaclass/options_backtester](https://github.com/lambdaclass/options_backtester) `data-v1` mirror |
| Strike selection | For each leg, the strike whose delta is closest to the target, in the expiry nearest 365 DTE (at least 270). A trade or roll is skipped if any leg would be more than 0.15 from its target delta |
| Fills | Mid ± 25% of the bid/ask spread (buy above mid, sell below) |
| Profit-taking roll | Leg profit ≥ 3.3% of notional (the note's "$1,000 on a ~$300 stock", scaled) **and** leg delta drifted ≥ 0.10 from target |
| Data cleaning | Quotes with a zero bid, a spread wider than 50% of mid, or a price below intrinsic value are rejected. A missing quote is estimated from the stock move, and never below intrinsic value; OptionMetrics leaves delta blank for deep-ITM options trading at intrinsic |
| Corporate actions | Prices and strikes are converted to current share units: AAPL (2014, 2020), GOOGL (2014 share-class split, 2022) and AVGO (2024) |
| Sizing | One contract set at a time. Returns are on the 100-share notional at entry, summed rather than compounded |
| Two test modes | **signal**: the note's entry filter (RSI threshold 40). **always**: re-enter the day after every exit |

---

## 7. Limitations

- **Judgement calls had to be turned into fixed rules**: the RSI threshold of 40 (daily), the roll trigger, and the stop applied without the "no signs of reversal" condition. Different choices will change the results.
- **Not modelled:** early assignment of short ITM puts (relevant before ex-dividend dates), commissions, and margin. "Capital at risk" means the maximum loss at expiry, not broker buying power.
- **Five stocks chosen with hindsight.** They are large, successful companies, so any long-biased structure looks good on them.
- **Max drawdown is measured on summed returns per 100-share position.** For the stopped-out versions it can exceed −100%, meaning cumulative losses larger than one position's notional.

---

## 8. How to run

```bash
conda create -n bullgan python=3.12 -y && conda activate bullgan
pip install -r requirements.txt wrds
python scripts/download_data.py qqq spy                  # ETF data (~1 GB)
python scripts/download_wrds.py                          # single stocks (needs a WRDS account)
python scripts/run_backtest.py --tickers aapl msft avgo googl jpm --tag _stocks
python scripts/run_backtest.py --tickers aapl msft avgo googl jpm --mode always --no-stop --tag _stocks_nostop
python scripts/run_backtest.py                           # SPY + QQQ
python scripts/make_charts.py
```

Options include `--rsi-low 35`, `--spread 0.5` (fill at the bid/ask) and `--strategies stock bull_gan`.

```
src/data_loader.py   load + clean option chains
src/signals.py       entry filter (SMA, weekly trend, RSI)
src/strategies.py    leg definitions + parameters
src/engine.py        daily loop: enter, mark, roll, protect, exit
src/metrics.py       performance statistics
```

---

*Backtest and analysis: Tanmay Singh. For education and research only, not investment advice.*
