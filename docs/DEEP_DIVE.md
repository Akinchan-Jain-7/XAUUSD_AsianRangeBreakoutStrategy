# Deep dive: rules, decisions, methodology

## 1. Exact rules (all times UTC; IST = UTC + 5:30)

| Step | Rule |
|---|---|
| Asian range | High / low of 15m candles from 00:00 to 07:00 |
| 4H bias (fixed at 07:00) | Last *closed* 4H candle: close and EMA20 both above EMA50 → longs only; both below → shorts only; else no trade |
| Signal | First 15m candle between 07:00 and 16:00 that **closes** outside the range. With the bias → market entry at next open. Against it → no trade today |
| Stop | Range midpoint (skip if the signal close is within $0.50 of it) |
| Target | 2 × risk from the fill price |
| Time exit | 16:00 |
| Limits | One trade a day; never move the stop |

Position size: on Exness 0.01 lot = 1 oz = $1 per $1 move, so `lots = risk$ / (|entry − stop| × 100)`.
Average stop distance: about $6 in Dec 2024, $17 in 2025, $33 in 2026.

The Pine script ([`pine/xau_asian_range_breakout.pine`](../pine/xau_asian_range_breakout.pine)) reads the 4H
values with `request.security(..., close[1], lookahead_on)`, the standard no-repaint pattern, and charges
$0.175 per ounce per side, the same $0.35 round trip used in Python.

## 2. Key decisions

| Decision | Choice | Reason / evidence |
|---|---|---|
| Market | Gold over Bitcoin | Weekend close (no gap risk), lower volatility, clear session rhythm |
| Idea family | Session breakout over indicator pullbacks | An earlier one-year study (Nov 2025 – Nov 2026 data, not in this repo) found 28% of 540 pullback variants profitable out-of-sample vs 92% of 288 Asian-range breakout variants |
| Entry | Candle close + market order, not a pending stop order | Filters wick-only false breaks. The benchmark uses stop orders, so the comparison isolates this choice: +0.21R vs +0.12R per trade |
| Counter-trend first break | Stand aside for the day | A failed first move against the trend signals a contested day |
| Stop | Range midpoint | Grid median +33.2R vs ~+19R for 75% / 100% stops; half the position risk (but more noise stop-outs) |
| Target / exit | 2R, 16:00 | Best grid medians (2R +29.2R vs 25.4 / 27.5; 16:00 +30.4R vs 26.0 / 25.3); chosen on *both* years in leave-one-year-out |
| Range end | Kept 07:00 although 06:00 tested better (median +31.9R vs +19.6R) | The best range end flips between years (08:00 one year, 06:00 the other) — a fragile parameter. Re-tuning on test data inflates results |
| Units | R, same costs and fills for all strategies | Gold moved from ~$2,650 to >$4,000; dollar results would mostly reflect wider ranges |
| Risk | 0.5–1% per trade; stop and re-test beyond 15R below peak | Monte Carlo 95th-percentile drawdown is 14.3R (historical: 8.4R) |
| Combining | Don't run with a London stop-order breakout at full size | On 170 shared days both took the same direction every time (daily results correlate 0.75) |
| Not done | No long/short filter, no news filter | Shorts averaged +0.40R vs longs +0.11R, but Sep–Nov 2026 trades were all shorts in a falling market; filtering would fit the period |

## 3. Methodology

**Data.** Exness MT5 export, XAUUSD M15, 2 Dec 2024 – 13 Nov 2026 (45,434 candles). Not committed; to
export: MT5 → View → Symbols → XAUUSD → Bars → M15 → date range → Request → Export Bars.

**Time zones.** MT5 stamps candles in server time: GMT+2 in winter, GMT+3 in summer, switching on **EU**
dates (sanity check: each day's first candle prints at 01:00 server time). Converting with US dates
moves about 18 trades (10%) onto the wrong candle; the total reads +40.3R instead of +39.3R.
4H candles are rebuilt on the server clock, as MT5 draws them.

**Fills (identical for both strategies).** Stop assumed first when a candle touches stop and target;
gaps through the stop fill at the worse open; market entries at the next open; time exits at the last
candle's close; costs $0.35 (strategy) / $0.40 (benchmark) per round trip. The export's spread column
has a median of $0.06 at entry candles, so costs are deliberately pessimistic.

**Benchmark (textbook London breakout).** Range from broker day open to 08:00 London; at 08:00 a
buy-stop at the range high (H4 close above EMA50) or sell-stop at the low; stop on the far side;
target 2 × range; cancel at 15:00, close at 18:00 London.

## 4. Results

| | Strategy | Benchmark |
|---|---:|---:|
| Trades | 183 | 243 |
| Win rate | 54% | 55% |
| Total | +39.3R | +28.5R |
| Avg per trade | +0.21R | +0.12R |
| Profit factor | 1.54 | 1.43 |
| Max drawdown | 8.4R | 7.7R |
| t-statistic | 2.54 | 2.21 |

By year: 2024-25 91 trades +8.2R · 2025-26 92 trades +31.1R. Exits: 19% target, 34% stop, 46% time.

Stress tests (strategy):

- **81-variant grid** (range end 06/07/08 × target 1.5/2/2.5R × exit 15/16/17 × stop 50/75/100%):
  100% profitable, 94% profitable in both years, median +26.0R, worst +12.5R; live settings rank 5th.
- **Leave one year out:** 2024-25 held out → +5.9R; 2025-26 held out → +30.6R; total +36.5R.
- **Costs:** $0 +43.3R · $0.35 +39.3R · $0.80 +34.2R · $1.20 +29.6R · $2.00 +20.4R
  (2024-25 alone turns negative at $2.00: −5.0R).
- **Concentration:** +21.0R without the best 3 months.
- **Monte Carlo (20,000 resamples):** 5th-percentile total +14.2R; 95th-percentile drawdown 14.3R;
  chance of a losing year 4%.
- **TradingView vs Python:** 13 of 13 overlapping trades (23 Sep – 13 Nov 2026) on the same candle and
  direction; median entry gap $0.21 (OANDA vs Exness quotes). See `results/tradingview_check.csv`.

TradingView's own Strategy Tester (1 Sep – 3 Dec 2026, $10,000, 1% risk): 23 trades, +$1,524.78,
profit factor 3.36. A short, favourable window, shown for illustration only:

![TradingView Strategy Tester](../figures/tradingview/strategy_tester_sep-dec_2026.jpg)
![Two weeks on the chart](../figures/tradingview/overview_2026-11-16_26.jpg)

## 5. Limitations

1. Two years and one broker feed; the volatile 2025-26 did much of the work.
2. Rules written during Aug–Nov 2026, inside the test period (partly in-sample).
3. Live settings rank 5th of 81, so expect closer to the median (~+13R a year).
4. 15m candles hide the order of stop and target within a candle (handled conservatively).
5. No news filter; flat cost model.
