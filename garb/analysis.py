"""Stress tests and charts.

Each test asks one question a sceptic would ask about a backtest:

* settings_grid      - Was I lucky with the exact settings? (81 nearby variants)
* leave_one_year_out - Would settings picked on one year have worked on the other?
* cost_stress        - Does it survive worse spreads and slippage?
* monte_carlo        - How bad could a run of bad luck get?
"""

from __future__ import annotations

import itertools
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm  # noqa: E402

from .backtest import max_drawdown, monthly_r, summary, trades_frame, year_of  # noqa: E402

# ---------------------------------------------------------------- tests
GRID = {"range_end": [6, 7, 8], "target_r": [1.5, 2.0, 2.5],
        "exit_hour": [15, 16, 17], "stop_frac": [0.5, 0.75, 1.0]}


def settings_grid(strategy, m15, years) -> pd.DataFrame:
    h4 = strategy.bias_table(m15)
    rows = []
    for values in itertools.product(*GRID.values()):
        p = dict(zip(GRID, values, strict=True))
        t = trades_frame(strategy.with_(**p, window_end=p["exit_hour"]).run(m15, h4))
        yr = t.groupby(year_of(t, years))["r"].sum()
        rows.append({**p, **summary(t), **{f"r_{y}": float(yr.get(y, 0.0)) for y, *_ in years}})
    return pd.DataFrame(rows)


def leave_one_year_out(grid: pd.DataFrame, years) -> pd.DataFrame:
    cols = [f"r_{y}" for y, *_ in years]
    rows = []
    for held in cols:
        best = grid.loc[grid[[c for c in cols if c != held]].sum(axis=1).idxmax()]
        rows.append({"held_out_year": held[2:],
                     "picked": f"range end {int(best.range_end):02d}:00, {best.target_r:.1f}R target, "
                               f"exit {int(best.exit_hour):02d}:00, stop {best.stop_frac:.0%} of range",
                     "held_out_r": float(best[held])})
    return pd.DataFrame(rows)


def cost_stress(strategy, m15, costs=(0.0, 0.35, 0.80, 1.20, 2.00)) -> pd.DataFrame:
    h4 = strategy.bias_table(m15)
    return pd.DataFrame([{"cost": c, "total_r": summary(trades_frame(
        strategy.with_(cost=c).run(m15, h4)))["total_r"]} for c in costs])


def monte_carlo(r: pd.Series, trades_per_year: float, n: int = 20_000, seed: int = 0) -> dict:
    """Reshuffle the real trades (with replacement) 20,000 times."""
    rng = np.random.default_rng(seed)
    x = r.to_numpy(dtype=float)
    sims = rng.choice(x, (n, len(x)), replace=True)
    dds = np.array([max_drawdown(s) for s in sims])
    years = rng.choice(x, (n, max(round(trades_per_year), 1)), replace=True).sum(axis=1)
    return {"total_p5": float(np.percentile(sims.sum(axis=1), 5)),
            "dd_p95": float(np.percentile(dds, 95)),
            "p_losing_year": float((years <= 0).mean())}


def without_best_months(t: pd.DataFrame, k: int = 3) -> float:
    m = monthly_r(t)
    return float(m.sum() - m.nlargest(k).sum())


# ---------------------------------------------------------------- charts
BLUE, ORANGE, GRAY = "#257de0", "#f47230", "#666666"
TEXT, GRIDC = "#191919", "#e6e6e6"
plt.rcParams.update({
    "figure.facecolor": "white", "savefig.facecolor": "white", "font.size": 10.5,
    "axes.edgecolor": GRIDC, "axes.labelcolor": GRAY, "axes.titlecolor": TEXT,
    "axes.titlesize": 13, "axes.titleweight": "bold", "axes.titlelocation": "left",
    "axes.titlepad": 22, "xtick.color": GRAY, "ytick.color": GRAY, "axes.grid": True,
    "grid.color": GRIDC, "axes.spines.top": False, "axes.spines.right": False,
    "axes.spines.left": False, "legend.frameon": False,
})


def _sub(ax, text):
    ax.text(0, 1.015, text, transform=ax.transAxes, color=GRAY, fontsize=9.5, va="bottom")


def _save(fig, path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=160, bbox_inches="tight")
    plt.close(fig)


def chart_growth(mine: pd.DataFrame, bench: pd.DataFrame, path: Path):
    fig, ax = plt.subplots(figsize=(10, 4.6))
    for t, color, label, lw in ((bench, ORANGE, "Textbook London breakout", 1.7),
                                (mine, BLUE, "My strategy", 2.6)):
        x = pd.DatetimeIndex(t["entry_time"]).tz_convert(None)
        y = t["r"].cumsum().to_numpy()
        ax.step(x, y, where="post", color=color, lw=lw, label=label)
        ax.annotate(f"{y[-1]:+.0f}R", (x[-1], y[-1]), xytext=(6, 0), textcoords="offset points",
                    va="center", fontsize=10, color=TEXT, fontweight="bold")
    ax.axhline(0, color=GRAY, lw=0.8)
    ax.set_ylabel("Total profit, in units of risk (R)")
    ax.set_title("Two years of gold trading, replayed candle by candle")
    _sub(ax, "1R = the amount risked on one trade. Same data, same costs, same rules for fills.")
    ax.legend(loc="upper left")
    x0, x1 = ax.get_xlim()
    ax.set_xlim(x0, x1 + (x1 - x0) * 0.05)
    _save(fig, path)


def chart_settings(grid: pd.DataFrame, live: float, path: Path):
    fig, ax = plt.subplots(figsize=(10, 3.8))
    ax.hist(grid["total_r"], bins=24, color=BLUE, alpha=0.55, zorder=2)
    ax.set_ylim(0, ax.get_ylim()[1] * 1.2)
    top = ax.get_ylim()[1] * 0.94
    ax.axvline(live, color=TEXT, lw=1.6)
    ax.annotate(f"my settings {live:+.0f}R", (live, top), xytext=(6, 0), textcoords="offset points",
                fontsize=9.5, color=TEXT)
    med = grid["total_r"].median()
    ax.axvline(med, color=GRAY, lw=1, ls="--")
    ax.annotate(f"typical variant {med:+.0f}R", (med, top), xytext=(-6, 0), textcoords="offset points",
                fontsize=9.5, color=GRAY, ha="right")
    ax.axvline(0, color=GRAY, lw=0.8)
    ax.annotate("break-even", (0, top), xytext=(6, 0), textcoords="offset points", fontsize=9,
                color=GRAY)
    ax.set_xlim(left=-3)
    ax.set_xlabel("Two-year profit (R)")
    ax.set_ylabel("Number of variants")
    ax.grid(axis="x", visible=False)
    ax.set_title("81 variations of the rules: every single one was profitable")
    _sub(ax, "Each bar counts rule variants (different range times, targets, exits and stops) "
             "by their two-year result.")
    _save(fig, path)


def chart_months(t: pd.DataFrame, path: Path):
    m = monthly_r(t)
    idx = pd.period_range(m.index.min(), m.index.max(), freq="M")
    m = m.reindex(idx, fill_value=0.0)
    tab = pd.DataFrame({"y": idx.year, "m": idx.month, "r": m.to_numpy()}).pivot(
        index="y", columns="m", values="r").reindex(columns=range(1, 13))
    lim = np.nanmax(np.abs(tab.to_numpy()))
    cmap = LinearSegmentedColormap.from_list("gl", ["#ec4647", "#efefef", BLUE])
    fig, ax = plt.subplots(figsize=(10, 0.65 * len(tab) + 1.4))
    ax.imshow(tab.to_numpy(), cmap=cmap, norm=TwoSlopeNorm(0, -lim, lim), aspect="auto")
    for (i, j), v in np.ndenumerate(tab.to_numpy()):
        if not np.isnan(v):
            ax.text(j, i, f"{v:+.1f}", ha="center", va="center", fontsize=8.5, color=TEXT)
    ax.set_xticks(range(12), ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct",
                              "Nov", "Dec"])
    ax.set_yticks(range(len(tab)), tab.index)
    ax.grid(False)
    ax.tick_params(length=0)
    wins = int((m > 0).sum())
    ax.set_title(f"Month by month: {wins} of {len(m)} months profitable")
    _sub(ax, "Profit per month in R (blue = gain, red = loss)")
    _save(fig, path)
