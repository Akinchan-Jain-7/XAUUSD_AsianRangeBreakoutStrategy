# Gold Trading Strategy: Asian Range Breakout

[![tests](https://github.com/Akinchan-Jain-7/XAUUSD_AsianRangeBreakoutStrategy/actions/workflows/tests.yml/badge.svg)](https://github.com/Akinchan-Jain-7/XAUUSD_AsianRangeBreakoutStrategy/actions/workflows/tests.yml)
![Python](https://img.shields.io/badge/Python-3.10+-blue) ![TradingView](https://img.shields.io/badge/TradingView-Pine%20Script%20v6-131722)

I have been day trading for about two years, mostly gold. This project turns one of my chart observations into
a rule-based strategy, then tests it the way a sceptic would: on two years of real price data, against the
standard version of the idea, and with checks designed to expose luck.

**In one line:** the strategy made **+39R** over two years (R = the amount risked per trade), beat the
textbook version by about 40%, and stayed profitable under every variation I tested.

<p align="center">
  <img src="figures/tradingview/target_2026-11-25.jpg" width="880" alt="Real trade on TradingView: price breaks below the morning range and reaches the profit target">
  <br><sub>A real trade from my TradingView chart (25 Nov 2026, times in IST).</sub>
</p>

---

## The idea, without the jargon

Gold trades around the clock, but not evenly:

1. **Asian morning (05:30 – 12:30 IST): quiet.** Price drifts inside a narrow box. The teal and orange
   lines above mark the top and bottom of that box.
2. **London opens (12:30 IST): busy.** Big participants arrive, and price usually breaks out of the box.
3. **The question is which way.** I only trade the break that agrees with the bigger trend (read from the
   4-hour chart). The red shading above means "today the trend is down, only sell."

So the strategy waits for one thing: a clear break out of the morning box, in the direction of the
trend. Then it sets a loss limit (the grey line, halfway back into the box) and a profit target twice as
far away, and closes the trade by 21:30 IST no matter what. **One trade a day at most, about 10 minutes of
attention.**

| Loss limit hit (24 Nov) | Closed at end of day (18 Nov) |
|---|---|
| <img src="figures/tradingview/stop_2026-11-24.jpg" alt="A losing trade"> | <img src="figures/tradingview/time_2026-11-18.jpg" alt="A trade closed at the end of the day"> |
| Not every trade works: here the loss limit was hit for −1R. Losses are planned and capped. | Neither level reached, so the trade closes at 21:30 for a small gain. Almost half of all trades end this way. |

---

## Does it work? Results on two years of real data

I replayed **45,434 fifteen-minute candles** of gold prices (Dec 2024 – Nov 2026) in Python, trade by
trade, with realistic costs, and compared it with the textbook way of trading the same idea.

<p align="center"><img src="figures/growth.png" width="880" alt="Growth of the strategy vs the textbook version"></p>

| | My strategy | Textbook version |
|---|---:|---:|
| Total profit (in units of risk) | **+39.3R** | +28.5R |
| Profit per trade | **+0.21R** | +0.12R |
| Winning trades | 54% | 55% |
| Gross profit ÷ gross loss | **1.54** | 1.43 |
| Worst losing stretch | 8.4R | 7.7R |
| Result by year | +8.2R, then **+31.1R** | +14.9R, then +13.6R |
| Profitable months | 17 of 24 | – |
| Trades | 183 | 243 |

*+1R means "won the amount I risked". At 1% risk per trade, +39R is roughly +39% on the account over two
years.* Data: Exness MetaTrader 5, XAUUSD 15-minute candles, 1 Dec 2024 – 13 Nov 2026. Every trade is
listed in [`results/trades.csv`](results/trades.csv); all numbers are in [`results/summary.md`](results/summary.md).

**The same rules on TradingView.** My Pine Script version on TradingView's Strategy Tester (1 Sep – 3 Dec
2026, the history my plan shows, $10,000 account, 1% risk per trade): 23 trades, 70% winners,
**+$1,524.78 (+15.25%)**, worst dip $323 (2.9%). Three months is a short, favourable window, so the
two-year test above is the real evidence.

<p align="center"><img src="figures/tradingview/strategy_tester_sep-dec_2026.jpg" width="880" alt="TradingView Strategy Tester: +1,524.78 USD, 23 trades, profit factor 3.36"></p>

---

## How I tried to prove myself wrong

A good backtest result is easy to produce by accident. These checks are what make this one believable:

| Sceptic's question | What I tested | Result |
|---|---|---|
| "You just got lucky with the exact settings." | Re-ran 81 variations (different times, targets, exits, loss limits). | **81 of 81 profitable.** The typical variation made +26R. |
| "You tuned it to past data." | Picked the best settings using one year only, then tested them on the other, unseen year. | Still **+36.5R** on unseen data. |
| "Real trading costs will kill it." | Charged up to 6× the normal trading cost per trade. | Still **+20R**. |
| "It's all one or two lucky months." | Removed the 3 best months. | Still **+21R**. |
| "The code has a bug." | Built it twice: once in TradingView (Pine Script), once in Python, on two different brokers' data. | **13 of 13 trades matched** to the same 15-minute candle. |
| "How bad can it get?" | Reshuffled the 183 trades 20,000 times. | Worst realistic losing streak: about 14R. Chance of a losing year: about 4%. |

<p align="center"><img src="figures/settings_test.png" width="880" alt="81 variations of the rules, all profitable"></p>

I also found and fixed a subtle bug: the broker's clock follows European daylight saving, not American.
For about three weeks a year that shifts the "morning box" by an hour. It didn't change the conclusion,
but it is now covered by a test.

**And what doesn't look as good** (I think this matters as much as the strengths):

- The first year was weak (+8R), the second strong (+31R). The edge is real but depends on how active
  gold is.
- Two years is still a limited sample, and I designed the rules partly during that period. That is why
  I plan around the typical variation's result, not the best headline.

<p align="center"><img src="figures/months.png" width="880" alt="Profit by month"></p>

---

## Skills this project shows

- **Chart reading → hypothesis.** Turned a pattern I saw repeatedly as a trader (quiet Asia, breakout at
  London open) into precise, testable rules.
- **Analytical rigour.** Benchmarked against the standard approach, stress-tested for luck, overfitting,
  costs and concentration, and reported the weaknesses alongside the strengths.
- **Engineering.** Pine Script strategy on TradingView, a Python backtester written from scratch (pandas,
  NumPy, matplotlib), time-zone handling, unit tests and CI.
- **Decision-making under uncertainty.** Kept my original settings even where a different value tested
  better, because re-tuning on the same data inflates results. Position size and a "stop trading" rule
  come from the worst realistic losing streak, not the best result.

---

## Inside the repo

```
pine/xau_asian_range_breakout.pine   the strategy as I run it on TradingView
garb/data.py                          loads MetaTrader 5 price exports, converts broker time to UTC
garb/backtest.py                      the strategy, the textbook benchmark, trade simulation, statistics
garb/analysis.py                      stress tests and charts
run_study.py                          one command to reproduce every number and chart
tests/                                rules, fills and time zones
results/summary.md                    full results  ·  results/trades.csv  every trade
docs/DEEP_DIVE.md                     exact rules, design decisions and methodology
```

**Reproduce:** `pip install -r requirements.txt`, export XAUUSD M15 bars from MetaTrader 5 into `data/`
(steps in the deep dive), then `python run_study.py --m15 data/<your file>.csv`. It takes about 30 seconds.

---

*Research and education, not financial advice. Backtested results are not live results.*
