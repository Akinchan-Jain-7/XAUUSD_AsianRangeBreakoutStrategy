"""Reproduce every number and chart in the README.

    python run_study.py --m15 data/XAUUSD_M15.csv
"""

import argparse
from pathlib import Path

import pandas as pd

from garb import analysis as an
from garb.backtest import AsianRangeBreakout, LondonBreakout, study_years, summary, trades_frame, year_of
from garb.data import load_m15

ROOT = Path(__file__).parent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--m15", type=Path, required=True, help="MT5 XAUUSD M15 export")
    args = ap.parse_args()

    m15 = load_m15(args.m15)
    years = study_years(m15.index[0].normalize(), m15.index[-1])
    mine_s, bench_s = AsianRangeBreakout(), LondonBreakout()
    mine, bench = trades_frame(mine_s.run(m15)), trades_frame(bench_s.run(m15))
    (ROOT / "results").mkdir(exist_ok=True)
    out = mine.drop(columns=["day"]).assign(
        direction=mine["direction"].map({1: "long", -1: "short"}),
        entry_time=mine["entry_time"].dt.strftime("%Y-%m-%d %H:%M UTC"),
        exit_time=mine["exit_time"].dt.strftime("%Y-%m-%d %H:%M UTC"))
    out = out.round({"entry": 2, "stop": 2, "target": 2, "exit": 2, "risk": 2, "pnl": 2, "r": 3})
    out.rename(columns={"pnl": "pnl_usd_at_0.01_lot", "risk": "risk_usd"}).to_csv(
        ROOT / "results" / "trades.csv", index=False)

    grid = an.settings_grid(mine_s, m15, years)
    loyo = an.leave_one_year_out(grid, years)
    costs = an.cost_stress(mine_s, m15)
    mc = an.monte_carlo(mine["r"], len(mine) / len(years))
    yc = [f"r_{y}" for y, *_ in years]

    an.chart_growth(mine, bench, ROOT / "figures" / "growth.png")
    an.chart_settings(grid, mine["r"].sum(), ROOT / "figures" / "settings_test.png")
    an.chart_months(mine, ROOT / "figures" / "months.png")

    # TradingView cross-check
    tv = pd.read_csv(ROOT / "data" / "tradingview_trades_2026-09_2026-11.csv")
    tv["entry_time"] = (pd.to_datetime(tv["entry_time_ist"]).dt.tz_localize("Asia/Kolkata")
                        .dt.tz_convert("UTC"))
    tv = tv[tv["entry_time"] < mine["entry_time"].max().normalize() + pd.Timedelta(days=1)]
    chk = tv.merge(mine, on="entry_time", how="left", suffixes=("_tv", "_py"))
    chk["match"] = chk["direction_tv"] == chk["direction_py"]
    chk["entry_gap_usd"] = (chk["entry_py"] - chk["entry_tv"]).abs().round(2)
    chk[["trade", "entry_time", "direction_tv", "direction_py", "entry_tv", "entry_py",
         "entry_gap_usd", "match"]].to_csv(ROOT / "results" / "tradingview_check.csv", index=False)

    s, b = summary(mine), summary(bench)
    by_year = mine.groupby(year_of(mine, years))["r"].agg(["count", "sum"])
    lines = [
        "# Results", "",
        f"Data: {args.m15.name}, {m15.index[0]:%d %b %Y} to {m15.index[-1]:%d %b %Y} "
        f"({len(m15):,} candles).", "",
        "| | My strategy | Textbook London breakout |", "|---|---:|---:|",
    ]
    rows = [("Trades", "trades", "{:d}"), ("Win rate", "win_rate", "{:.0%}"),
            ("Total profit", "total_r", "{:+.1f}R"), ("Average per trade", "avg_r", "{:+.2f}R"),
            ("Profit factor", "profit_factor", "{:.2f}"), ("Worst drawdown", "max_drawdown_r", "{:.1f}R"),
            ("t-statistic", "t_stat", "{:.2f}"), ("Longest losing streak", "losing_streak", "{:d}"),
            ("Profit at 0.01 lot", "pnl_001_lot", "${:,.0f}")]
    lines += [f"| {lbl} | {f.format(s[k])} | {f.format(b[k])} |" for lbl, k, f in rows]
    lines += ["", "## By year", "", "| Year | Trades | Profit |", "|---|---:|---:|"]
    lines += [f"| {y} | {int(r['count'])} | {r['sum']:+.1f}R |" for y, r in by_year.iterrows()]
    lines += ["", "## Stress tests", "",
              f"- 81 rule variants: {(grid['total_r'] > 0).mean():.0%} profitable, "
              f"{(grid[yc] > 0).all(axis=1).mean():.0%} profitable in every year, median "
              f"{grid['total_r'].median():+.1f}R, worst {grid['total_r'].min():+.1f}R, my settings rank "
              f"{int((grid['total_r'] > s['total_r']).sum()) + 1} of 81.",
              f"- Leave one year out: held-out total {loyo['held_out_r'].sum():+.1f}R"]
    lines += [f"  - {r.held_out_year}: picked '{r.picked}' -> {r.held_out_r:+.1f}R" for r in loyo.itertuples()]
    lines += ["- Cost per trade: " + ", ".join(f"${r.cost:.2f} -> {r.total_r:+.1f}R" for r in costs.itertuples()),
              f"- Without the best 3 months: {an.without_best_months(mine):+.1f}R",
              f"- Monte Carlo (20,000 reshuffles): 5th-percentile total {mc['total_p5']:+.1f}R, "
              f"95th-percentile drawdown {mc['dd_p95']:.1f}R, chance of a losing year {mc['p_losing_year']:.0%}",
              f"- TradingView cross-check: {int(chk['match'].sum())} of {len(chk)} trades match "
              f"(median entry gap ${chk['entry_gap_usd'].median():.2f})",
              f"- Exits: {s['pct_target']:.0%} target, {s['pct_stop']:.0%} stop, {s['pct_time']:.0%} time exit"]
    (ROOT / "results" / "summary.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
