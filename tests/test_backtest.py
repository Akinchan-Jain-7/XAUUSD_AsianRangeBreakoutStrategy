"""Rules, fills and time zones, checked on small hand-built examples."""

from datetime import datetime

import numpy as np
import pandas as pd
import pytest

from garb.backtest import AsianRangeBreakout, max_drawdown, profit_factor, simulate_exit
from garb.data import dst_window_utc, server_to_utc

DAY = pd.Timestamp("2025-03-04", tz="UTC")


def make_day(path):
    """One day of 15m candles; Asian range exactly 2990-3010; later closes from ``path``."""
    idx = pd.date_range(DAY, DAY + pd.Timedelta(hours=20), freq="15min", inclusive="left")
    closes, last = [], 3000.0
    for t in idx:
        k = t.strftime("%H:%M")
        last = {"03:00": 3010.0, "05:00": 2990.0}.get(k, 3000.0) if t.hour < 7 else path.get(k, last)
        closes.append(last)
    df = pd.DataFrame({"open": [3000.0, *closes[:-1]], "close": closes}, index=idx)
    pad = pd.Series(0.5, index=idx).where(idx.hour >= 7, 0.0)
    df["high"] = df[["open", "close"]].max(axis=1) + pad
    df["low"] = df[["open", "close"]].min(axis=1) - pad
    df["server_time"] = (df.index + pd.Timedelta(hours=2)).tz_localize(None)
    return df


def bias(v):
    return pd.DataFrame({"close_time": [DAY - pd.Timedelta(hours=2)], "bias": [v]})


def test_breakout_entry_stop_and_target():
    t = AsianRangeBreakout().run(make_day({"08:00": 3012.0, "08:15": 3013.0}), bias(1))[0]
    assert t.entry_time == DAY + pd.Timedelta(hours=8, minutes=15)
    assert (t.entry, t.stop, t.target) == (3012.0, 3000.0, pytest.approx(3036.0))


def test_first_break_against_trend_ends_the_day():
    assert AsianRangeBreakout().run(make_day({"08:00": 2988.0, "08:15": 3000.0, "09:00": 3012.0}),
                                    bias(1)) == []


def test_no_trend_no_trade_and_no_late_entries():
    assert AsianRangeBreakout().run(make_day({"08:00": 3012.0}), bias(0)) == []
    assert AsianRangeBreakout().run(make_day({"16:30": 3012.0}), bias(1)) == []


def test_4h_candle_still_forming_at_7am_is_ignored():
    h4 = pd.DataFrame({"close_time": [DAY - pd.Timedelta(hours=2), DAY + pd.Timedelta(hours=8)],
                       "bias": [-1, 1]})
    assert AsianRangeBreakout().run(make_day({"08:00": 3012.0}), h4) == []


def test_future_prices_cannot_change_a_past_trade():
    bars = make_day({"08:00": 3012.0, "08:15": 3013.0})
    base = AsianRangeBreakout().run(bars, bias(1))[0]
    later = bars.index > base.exit_time
    bars.loc[later, ["open", "high", "low", "close"]] *= 1.5
    again = AsianRangeBreakout().run(bars, bias(1))[0]
    assert (again.entry, again.exit, again.reason) == (base.entry, base.exit, base.reason)


T = pd.date_range("2025-01-06 08:00", periods=4, freq="15min", tz="UTC")


def fill(o, h, low, c):
    return simulate_exit(*(np.array(x, float) for x in (o, h, low, c)), T, 0, 1, 99.0, 104.0,
                         T[0] + pd.Timedelta(hours=1))


def test_stop_counts_first_and_gaps_fill_at_worse_price():
    assert fill([100] * 4, [105] * 4, [98] * 4, [100] * 4)[1:] == (99.0, "stop")
    assert fill([100, 97, 97, 97], [100.5, 98, 98, 98], [99.5, 96, 96, 96], [100, 97, 97, 97])[1:] == (
        97.0, "stop")


def test_time_exit():
    assert fill([100] * 4, [101] * 4, [99.5] * 4, [100, 100.2, 100.4, 100.6])[2] == "time"


def test_broker_clock_follows_eu_daylight_saving():
    assert dst_window_utc(2025, "EU") == (datetime(2025, 3, 30, 1), datetime(2025, 10, 26, 1))
    stamps = pd.DatetimeIndex(["2025-01-15 09:00", "2025-07-15 10:00", "2025-03-20 09:00"])
    assert list(server_to_utc(stamps, 2, "EU").hour) == [7, 7, 7]
    assert server_to_utc(stamps[2:], 2, "US")[0].hour == 6  # the wrong calendar is an hour off


def test_stats():
    r = [1, -1, -1, 2, -1, -1, -1, 3]
    assert max_drawdown(r) == 3 and profit_factor(r) == pytest.approx(1.2)
