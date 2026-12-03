"""Backtest engine, the strategy, one benchmark, and performance statistics.

Results are measured in R: the profit or loss of a trade divided by the
amount risked on it. +2R means "won twice what was risked", -1R means "lost
the planned amount". R makes years and strategies comparable even though gold
rose from about $2,650 to over $4,000 during the test.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from .data import resample_h4

LONDON = ZoneInfo("Europe/London")


# ==========================================================================
# Trades and fills
# ==========================================================================
@dataclass
class Trade:
    day: pd.Timestamp
    direction: int  # +1 long, -1 short
    entry_time: pd.Timestamp
    entry: float
    stop: float
    target: float
    exit_time: pd.Timestamp
    exit: float
    reason: str  # "target" | "stop" | "time"
    cost: float

    @property
    def risk(self) -> float:
        return abs(self.entry - self.stop)

    @property
    def pnl(self) -> float:
        """Net result in $ per ounce (= $ at 0.01 lot on Exness)."""
        return (self.exit - self.entry) * self.direction - self.cost

    @property
    def r(self) -> float:
        return self.pnl / self.risk


def trades_frame(trades: list[Trade]) -> pd.DataFrame:
    cols = list(Trade.__dataclass_fields__) + ["risk", "pnl", "r"]
    rows = [{**asdict(t), "risk": t.risk, "pnl": t.pnl, "r": t.r} for t in trades]
    return pd.DataFrame(rows, columns=cols)


def simulate_exit(o, h, low, c, times, start, direction, stop, target, exit_before, fill_bar=False):
    """Walk forward from bar ``start`` until the stop, the target or the time exit.

    Conservative fill rules, identical for every strategy:
    * if one 15m candle touches both stop and target, the stop counts first;
    * if a candle opens beyond the stop (a gap), the exit is at that worse open;
    * otherwise the trade closes at the last candle's close before ``exit_before``.
    """
    last = start
    for i in range(start, len(o)):
        if times[i] >= exit_before:
            break
        last = i
        gap = not (fill_bar and i == start)
        if direction == 1:
            if gap and o[i] <= stop:
                return times[i], o[i], "stop"
            if low[i] <= stop:
                return times[i], stop, "stop"
            if gap and o[i] >= target:
                return times[i], o[i], "target"
            if h[i] >= target:
                return times[i], target, "target"
        else:
            if gap and o[i] >= stop:
                return times[i], o[i], "stop"
            if h[i] >= stop:
                return times[i], stop, "stop"
            if gap and o[i] <= target:
                return times[i], o[i], "target"
            if low[i] <= target:
                return times[i], target, "target"
    return times[last] + pd.Timedelta(minutes=15), c[last], "time"


def last_closed(table: pd.DataFrame, t: pd.Timestamp):
    """Latest 4H candle that had fully closed by time ``t``.

    The only way strategies read the 4H chart, so they can never peek at a
    candle that was still forming (no look-ahead).
    """
    pos = table["close_time"].searchsorted(t, side="right") - 1
    return None if pos < 0 else table.iloc[pos]


def ema(series: pd.Series, length: int) -> pd.Series:
    """EMA seeded with a simple average, matching TradingView's ta.ema."""
    v = series.to_numpy(dtype=float)
    out = np.full(len(v), np.nan)
    if len(v) >= length:
        a = 2.0 / (length + 1)
        out[length - 1] = v[:length].mean()
        for i in range(length, len(v)):
            out[i] = a * v[i] + (1 - a) * out[i - 1]
    return pd.Series(out, index=series.index)


# ==========================================================================
# The strategy
# ==========================================================================
@dataclass(frozen=True)
class AsianRangeBreakout:
    """Gold Asian Range Breakout + 4H Bias. Times in UTC.

    1. Asian range = high/low of 15m candles from ``range_start`` to ``range_end``.
    2. At ``range_end`` read the last closed 4H candle: close and EMA20 above
       EMA50 -> longs only; both below -> shorts only; otherwise no trade.
    3. First 15m candle to CLOSE outside the range before ``window_end``:
       with the bias -> enter at the next open; against it -> done for the day.
    4. Stop at ``stop_frac`` of the range back from the broken edge (0.5 =
       midpoint). Target = ``target_r`` x risk. Close at ``exit_hour``.
    """

    name: str = "Asian Range Breakout"
    range_start: int = 0
    range_end: int = 7
    window_end: int = 16
    exit_hour: int = 16
    target_r: float = 2.0
    stop_frac: float = 0.5
    ema_fast: int = 20
    ema_slow: int = 50
    min_risk: float = 0.5
    cost: float = 0.35

    def with_(self, **kw):
        return replace(self, **kw)

    def bias_table(self, m15: pd.DataFrame) -> pd.DataFrame:
        h4 = resample_h4(m15)
        fast, slow = ema(h4["close"], self.ema_fast), ema(h4["close"], self.ema_slow)
        up = (h4["close"] > slow) & (fast > slow)
        down = (h4["close"] < slow) & (fast < slow)
        h4["bias"] = np.select([up, down], [1, -1], 0)
        return h4

    def run(self, m15: pd.DataFrame, h4: pd.DataFrame | None = None) -> list[Trade]:
        h4 = self.bias_table(m15) if h4 is None else h4
        out = []
        for day, bars in m15.groupby(m15.index.normalize()):
            t = self._day(day, bars, h4)
            if t is not None:
                out.append(t)
        return out

    def _day(self, day, bars, h4):
        times = bars.index
        hours = times.hour + times.minute / 60
        rng = (hours >= self.range_start) & (hours < self.range_end)
        if rng.sum() < 16:
            return None
        hi, lo = float(bars["high"][rng].max()), float(bars["low"][rng].min())
        width = hi - lo
        first = int(np.argmax(hours >= self.range_end))
        if width <= 0 or hours[first] < self.range_end:
            return None
        row = last_closed(h4, day + pd.Timedelta(hours=self.range_end))
        bias = 0 if row is None else int(row["bias"])
        if bias == 0:
            return None

        o, h, low, c = (bars[k].to_numpy() for k in ("open", "high", "low", "close"))
        window_end = day + pd.Timedelta(hours=self.window_end)
        exit_at = day + pd.Timedelta(hours=self.exit_hour)
        for i in range(first, len(bars) - 1):
            if times[i] + pd.Timedelta(minutes=15) >= window_end:
                return None
            direction = 1 if c[i] > hi else -1 if c[i] < lo else 0
            if direction == 0:
                continue
            if direction != bias:
                return None  # first break went against the trend: stand aside
            stop = (hi if direction == 1 else lo) - direction * self.stop_frac * width
            if (c[i] - stop) * direction <= self.min_risk:
                return None
            j = i + 1
            entry = float(o[j])
            risk = (entry - stop) * direction
            if times[j] >= exit_at or risk <= 0:
                return None
            target = entry + direction * self.target_r * risk
            xt, xp, why = simulate_exit(o, h, low, c, times, j, direction, stop, target, exit_at)
            return Trade(day, direction, times[j], entry, stop, target, xt, float(xp), why, self.cost)
        return None


# ==========================================================================
# Benchmark: the textbook London breakout (pending stop orders)
# ==========================================================================
@dataclass(frozen=True)
class LondonBreakout:
    """The standard way to trade the same idea, used as the yardstick.

    Range = broker day open to 08:00 London. At 08:00 London place a buy-stop
    at the range high (4H close above EMA50) or a sell-stop at the range low
    (below), stop on the far side of the range, target 2 x range. Cancel at
    15:00 London, close at 18:00 London.
    """

    name: str = "Textbook London Breakout"
    target_x_range: float = 2.0
    cost: float = 0.40

    def with_(self, **kw):
        return replace(self, **kw)

    def bias_table(self, m15):
        h4 = resample_h4(m15)
        line = ema(h4["close"], 50)
        h4["bias"] = np.select([h4["close"] > line, h4["close"] < line], [1, -1], 0)
        return h4

    def run(self, m15, h4=None):
        h4 = self.bias_table(m15) if h4 is None else h4
        out = []
        for day, bars in m15.groupby(m15["server_time"].dt.normalize().to_numpy()):
            t = self._day(pd.Timestamp(day), bars, h4)
            if t is not None:
                out.append(t)
        return out

    @staticmethod
    def _london(day, hour):
        return pd.Timestamp(day.year, day.month, day.day, hour, tz=LONDON).tz_convert("UTC")

    def _day(self, day, bars, h4):
        place, cancel, exit_at = (self._london(day, x) for x in (8, 15, 18))
        times = bars.index
        rng = times < place
        if rng.sum() < 16 or rng.all():
            return None
        hi, lo = float(bars["high"][rng].max()), float(bars["low"][rng].min())
        row = last_closed(h4, place)
        direction = 0 if row is None else int(row["bias"])
        if direction == 0 or hi <= lo:
            return None
        o, h, low, c = (bars[k].to_numpy() for k in ("open", "high", "low", "close"))
        level, stop = (hi, lo) if direction == 1 else (lo, hi)
        target = level + direction * self.target_x_range * (hi - lo)
        for i in range(int(np.argmax(~rng)), len(bars)):
            if times[i] >= cancel:
                return None
            if not (h[i] >= level if direction == 1 else low[i] <= level):
                continue
            entry = max(o[i], level) if direction == 1 else min(o[i], level)
            xt, xp, why = simulate_exit(o, h, low, c, times, i, direction, stop, target, exit_at, True)
            return Trade(day, direction, times[i], float(entry), stop, target, xt, float(xp), why,
                         self.cost)
        return None


# ==========================================================================
# Statistics
# ==========================================================================
def max_drawdown(r) -> float:
    eq = np.concatenate([[0.0], np.cumsum(np.asarray(r, dtype=float))])
    return float(np.max(np.maximum.accumulate(eq) - eq))


def profit_factor(x) -> float:
    x = np.asarray(x, dtype=float)
    loss = -x[x < 0].sum()
    return float(x[x > 0].sum() / loss) if loss > 0 else float("inf")


def t_stat(r) -> float:
    """Above about 2: an average this good is unlikely to come from luck alone."""
    x = np.asarray(r, dtype=float)
    return float(x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))) if len(x) > 1 else float("nan")


def longest_losing_streak(r) -> int:
    best = run = 0
    for x in np.asarray(r, dtype=float):
        run = run + 1 if x <= 0 else 0
        best = max(best, run)
    return best


def summary(t: pd.DataFrame) -> dict:
    if t.empty:
        return {"trades": 0, "total_r": 0.0}
    r = t["r"]
    dd = max_drawdown(r)
    why = t["reason"].value_counts(normalize=True)
    return {
        "trades": len(t), "win_rate": float((r > 0).mean()), "total_r": float(r.sum()),
        "avg_r": float(r.mean()), "profit_factor": profit_factor(r), "max_drawdown_r": dd,
        "return_over_dd": float(r.sum() / dd) if dd else float("inf"), "t_stat": t_stat(r),
        "losing_streak": longest_losing_streak(r), "pnl_001_lot": float(t["pnl"].sum()),
        "avg_risk_usd": float(t["risk"].mean()),
        **{f"pct_{k}": float(why.get(k, 0.0)) for k in ("target", "stop", "time")},
    }


def study_years(start, end):
    """Consecutive 12-month blocks from ``start`` (a short tail is dropped)."""
    out, a = [], start
    while (b := a + pd.DateOffset(years=1)) <= end + pd.Timedelta(days=31):
        out.append((f"{a.year}-{str(b.year)[2:]}", a, min(b, end)))
        a = b
    return out


def year_of(t: pd.DataFrame, years) -> pd.Series:
    label = pd.Series(index=t.index, dtype=object)
    for name, a, b in years:
        label[(t["entry_time"] >= a) & (t["entry_time"] < b)] = name
    return label


def monthly_r(t: pd.DataFrame) -> pd.Series:
    month = pd.DatetimeIndex(t["entry_time"]).tz_convert(None).to_period("M")
    return t.groupby(month)["r"].sum()
