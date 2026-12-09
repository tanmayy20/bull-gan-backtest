# Bull Gan Backtest

A backtest of the **Bull Gan** options strategy, a stock-replacement structure shared with me by a practitioner. It is compared with the two other stock-replacement trades from the same strategy note (Bullish Synthetic and ZEBRA) and with simply holding 100 shares.

It uses **real historical option chains** (bid/ask, IV, Greeks) for **SPY (2008–2025)** and **QQQ (2011–2025)**.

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

## 2. Method

| Item | Choice |
|---|---|
| Data | Daily EOD option chains with bid/ask and vendor Greeks ([philippdubach/options-data](https://github.com/philippdubach/options-data), via the [lambdaclass/options_backtester](https://github.com/lambdaclass/options_backtester) `data-v1` mirror) |
| Universe | SPY (Jan 2008 – Dec 2025), QQQ (Mar 2011 – Dec 2025) |
| Strike selection | For each leg, the strike whose delta is closest to the target, in the expiry nearest 365 DTE (at least 270) |
| Fills | Mid ± 25% of the bid/ask spread (buy above mid, sell below) |
| Profit-taking roll | Leg profit ≥ 3.3% of notional (the note's "$1,000 on a ~$300 stock", scaled) **and** leg delta drifted ≥ 0.10 from target |
| Data cleaning | Quotes with a zero bid, spread > 50% of mid, or price below intrinsic are rejected; the last good price is carried forward |
| Sizing | One contract set at a time. Returns are on the 100-share notional at entry, summed rather than compounded |
| Two test modes | **signal**: the note's entry filter (RSI threshold 40). **always**: re-enter the day after every exit, which isolates the structure from the timing |

The 50% stop is tested both on and off.

---

## 3. Results

### A. Pure structure test: always invested, no stop

| | Annual return | Max drawdown | Sharpe | Worst trade | Return on capital at risk |
|---|---|---|---|---|---|
| **QQQ** 100 shares | 19.2% | −42.9% | 0.88 | −15.7% | 15.1% |
| QQQ Bullish synthetic | 18.8% | −38.2% | 0.88 | −30.8% | 11.4% |
| QQQ ZEBRA | 13.0% | −39.2% | 0.85 | −30.5% | 30.8% |
| QQQ **Bull Gan** | **18.1%** | −43.4% | **0.88** | −34.3% | **37.6%** |
| QQQ Bull Gan Cover | 12.4% | −36.5% | 0.81 | −29.6% | 27.2% |
| **SPY** 100 shares | 11.8% | −63.6% | 0.63 | −32.0% | 10.3% |
| SPY Bullish synthetic | 11.5% | −63.3% | 0.61 | −27.5% | 8.2% |
| SPY ZEBRA | 5.1% | −33.7% | 0.40 | −14.9% | 20.3% |
| SPY **Bull Gan** | **9.2%** | **−36.0%** | 0.60 | −15.3% | **28.3%** |
| SPY Bull Gan Cover | 6.8% | −33.4% | 0.54 | −22.1% | 20.2% |

![qqq](results/equity_qqq_always_nostop.png)
![spy](results/equity_spy_always_nostop.png)

### B. Rules as written: entry filter + 50% stop

| | Annual return | Max drawdown | Sharpe | Worst trade | Trades | Stopped out |
|---|---|---|---|---|---|---|
| QQQ 100 shares | 13.7% | −36.1% | 0.72 | −17.6% | 14 | – |
| QQQ Bull Gan | 9.2% | **−26.5%** | 0.65 | −7.8% | 19 | 8 |
| QQQ Bull Gan Cover | 5.8% | −21.7% | 0.61 | −6.4% | 20 | 9 |
| SPY 100 shares | 10.0% | −40.0% | 0.68 | −8.7% | 15 | – |
| SPY Bull Gan | 3.4% | −32.5% | 0.32 | −7.6% | 20 | 12 |
| SPY Bull Gan Cover | 2.0% | −23.9% | 0.27 | −6.5% | 24 | 16 |

![qqq signal](results/equity_qqq_signal.png)

Full tables for every combination are in `results/summary_*.csv`. Every trade is in `results/*_trades.csv`, and every roll in `results/*_events.csv`.

---

## 4. Findings

1. **The stock-replacement claim holds.** On QQQ, Bull Gan earned almost the same as holding the shares (18.1% vs 19.2% a year, same Sharpe) while risking about a third of the capital. That gives a return on capital at risk of 37.6% vs 15.1%.
2. **The protection earns its cost in crashes.** On SPY, which includes 2008, Bull Gan's drawdown was −36% against −64% for the shares, for about 2.6 points a year less return.
3. **"Defined risk" is still a large loss.** Because of the 2x zone, the capped loss is around a third of notional. Without a stop, the worst single QQQ trade lost 34% of notional, more than the shares' worst trade (−16%).
4. **The 50% stop is the weakest rule.** It stopped out 40–65% of trades, usually in ordinary pullbacks that later recovered. It lowered drawdowns on QQQ but cut SPY returns from 5.4% to 3.4% a year in signal mode.
5. **The covered call (Bull Gan Cover) costs more than it saves.** It reduced drawdowns by 3–9 points but cost 1.5–6 points a year of return.
6. **The entry filter keeps you out of the market 25–50% of the time.** That lowers drawdowns but also lowers returns for every structure, including the shares.

---

## 5. Limitations

- **ETFs only.** The note targets single stocks such as AAPL, MSFT and AVGO. Free historical chains for those were not available, so results may differ for individual names, which are more volatile and have steeper skew.
- **The data vendor isn't named** by the dataset, and its Greeks are used as given.
- **Not modelled:** early assignment of short ITM puts (relevant before ex-dividend dates), commissions, and margin. "Capital at risk" means the maximum loss at expiry, not broker buying power.
- **Judgement calls had to be turned into fixed rules**, such as the RSI threshold of 40 and the roll trigger. Different choices will change the results.
- **QQQ is a hindsight winner**, so any long-biased structure looks good on it.

---

## 6. How to run

```bash
conda create -n bullgan python=3.12 -y && conda activate bullgan
pip install -r requirements.txt
python scripts/download_data.py qqq spy               # ~1 GB
python scripts/run_backtest.py                        # signal mode, 50% stop
python scripts/run_backtest.py --mode always --no-stop --tag _nostop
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
