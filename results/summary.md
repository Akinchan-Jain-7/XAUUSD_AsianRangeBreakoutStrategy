# Results

Data: XAUUSD_M15_202412020100_202611131845.csv, 01 Dec 2024 to 13 Nov 2026 (45,434 candles).

| | My strategy | Textbook London breakout |
|---|---:|---:|
| Trades | 183 | 243 |
| Win rate | 54% | 55% |
| Total profit | +39.3R | +28.5R |
| Average per trade | +0.21R | +0.12R |
| Profit factor | 1.54 | 1.43 |
| Worst drawdown | 8.4R | 7.7R |
| t-statistic | 2.54 | 2.21 |
| Longest losing streak | 5 | 5 |
| Profit at 0.01 lot | $956 | $1,014 |

## By year

| Year | Trades | Profit |
|---|---:|---:|
| 2024-25 | 91 | +8.2R |
| 2025-26 | 92 | +31.1R |

## Stress tests

- 81 rule variants: 100% profitable, 94% profitable in every year, median +26.0R, worst +12.5R, my settings rank 5 of 81.
- Leave one year out: held-out total +36.5R
  - 2024-25: picked 'range end 08:00, 2.0R target, exit 16:00, stop 50% of range' -> +5.9R
  - 2025-26: picked 'range end 06:00, 2.0R target, exit 16:00, stop 50% of range' -> +30.6R
- Cost per trade: $0.00 -> +43.3R, $0.35 -> +39.3R, $0.80 -> +34.2R, $1.20 -> +29.6R, $2.00 -> +20.4R
- Without the best 3 months: +21.0R
- Monte Carlo (20,000 reshuffles): 5th-percentile total +14.2R, 95th-percentile drawdown 14.3R, chance of a losing year 4%
- TradingView cross-check: 13 of 13 trades match (median entry gap $0.21)
- Exits: 19% target, 34% stop, 46% time exit
