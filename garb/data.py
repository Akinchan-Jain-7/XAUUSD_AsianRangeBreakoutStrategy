"""Loading MetaTrader 5 price exports and converting broker server time to UTC.

MT5 stamps every bar in the broker's *server* time, not UTC. The Exness server
used for this study runs on GMT+2 in winter and GMT+3 in summer, switching on
the EU daylight-saving dates. Every session rule in this project is defined in
UTC (or London time), so the first job is a correct server -> UTC conversion.

Getting this wrong is a silent bug: about three weeks a year the US and EU
clocks change on different dates, and a strategy keyed to "07:00" would read
the wrong candles. See docs/EVALUATION.md, "The timezone bug".
"""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

PRICE_COLUMNS = ["open", "high", "low", "close"]


# --------------------------------------------------------------------------
# Daylight-saving calendars
# --------------------------------------------------------------------------
def _last_sunday(year: int, month: int) -> datetime:
    """Last Sunday of a month (month must have 31 days: March or October)."""
    d = datetime(year, month, 31)
    return d - timedelta(days=(d.weekday() + 1) % 7)


def _nth_sunday(year: int, month: int, n: int) -> datetime:
    d = datetime(year, month, 1)
    first = d + timedelta(days=(6 - d.weekday()) % 7)
    return first + timedelta(weeks=n - 1)


def dst_window_utc(year: int, rule: str = "EU") -> tuple[datetime, datetime]:
    """Return (start, end) of summer time in UTC for a calendar year.

    EU: last Sunday of March 01:00 UTC -> last Sunday of October 01:00 UTC.
    US: second Sunday of March 07:00 UTC -> first Sunday of November 06:00 UTC
        (02:00 New York local time on both dates).
    """
    rule = rule.upper()
    if rule == "EU":
        return (
            _last_sunday(year, 3).replace(hour=1),
            _last_sunday(year, 10).replace(hour=1),
        )
    if rule == "US":
        return (
            _nth_sunday(year, 3, 2).replace(hour=7),
            _nth_sunday(year, 11, 1).replace(hour=6),
        )
    raise ValueError(f"unknown DST rule {rule!r}; use 'EU' or 'US'")


def server_to_utc(
    index: pd.DatetimeIndex,
    winter_offset_hours: int = 2,
    dst_rule: str = "EU",
) -> pd.DatetimeIndex:
    """Convert naive server-time stamps to tz-aware UTC.

    The server is ``winter_offset_hours`` ahead of UTC in winter and one hour
    more in summer. A stamp is treated as summer time when its winter-offset
    UTC equivalent falls inside the DST window; this is exact for every bar
    except the single hour around each switch, which has no gold trading.
    """
    naive = pd.DatetimeIndex(index)
    if naive.tz is not None:
        raise ValueError("server_to_utc expects naive server-time stamps")
    approx_utc = naive - pd.Timedelta(hours=winter_offset_hours)
    summer = np.zeros(len(naive), dtype=bool)
    for year in np.unique(approx_utc.year):
        start, end = dst_window_utc(int(year), dst_rule)
        summer |= (approx_utc >= start) & (approx_utc < end)
    offset = np.where(summer, winter_offset_hours + 1, winter_offset_hours)
    utc = naive - pd.to_timedelta(offset, unit="h")
    return pd.DatetimeIndex(utc).tz_localize("UTC")


# --------------------------------------------------------------------------
# File loading
# --------------------------------------------------------------------------
def load_mt5_csv(path: str | Path) -> pd.DataFrame:
    """Load an MT5 "Export Bars" file (or a plain OHLC CSV).

    Accepted layouts:
      * MT5 default: tab separated, ``<DATE> <TIME> <OPEN> <HIGH> <LOW> <CLOSE>
        <TICKVOL> <VOL> <SPREAD>`` with dates like ``2023.11.09``.
      * Any CSV with ``date`` + ``time`` columns or a single ``datetime``/``time``
        column, plus open/high/low/close.

    Returns a DataFrame indexed by naive *server* time, sorted, de-duplicated.
    """
    path = Path(path)
    sep = "\t" if "\t" in path.open(encoding="utf-8-sig").readline() else ","
    raw = pd.read_csv(path, sep=sep, encoding="utf-8-sig")
    raw.columns = [c.strip().strip("<>").lower() for c in raw.columns]

    if {"date", "time"} <= set(raw.columns):
        stamp = raw["date"].astype(str) + " " + raw["time"].astype(str)
    else:
        col = next((c for c in ("datetime", "time", "date", "timestamp") if c in raw.columns), None)
        if col is None:
            raise ValueError(f"{path.name}: no date/time column found in {list(raw.columns)}")
        stamp = raw[col].astype(str)
    stamp = stamp.str.replace(".", "-", n=2, regex=False)

    df = pd.DataFrame(
        {c: pd.to_numeric(raw[c], errors="coerce") for c in PRICE_COLUMNS},
    )
    df.index = pd.DatetimeIndex(pd.to_datetime(stamp, format="mixed"), name="server_time")
    if "spread" in raw.columns:
        df["spread_points"] = pd.to_numeric(raw["spread"], errors="coerce").to_numpy()
    df = df.dropna(subset=PRICE_COLUMNS)
    df = df[~df.index.duplicated(keep="last")].sort_index()
    _validate(df, path.name)
    return df


def _validate(df: pd.DataFrame, name: str) -> None:
    if df.empty:
        raise ValueError(f"{name}: no rows")
    bad = (df["high"] < df[["open", "close", "low"]].max(axis=1)) | (
        df["low"] > df[["open", "close", "high"]].min(axis=1)
    )
    if bad.any():
        raise ValueError(f"{name}: {int(bad.sum())} bars with high/low outside open/close")


def load_m15(
    path: str | Path,
    winter_offset_hours: int = 2,
    dst_rule: str = "EU",
) -> pd.DataFrame:
    """Load M15 bars and attach both clocks.

    Index: tz-aware UTC bar *open* time. Column ``server_time`` keeps the
    original stamp, which is needed to rebuild MT5's H4 candles and the
    broker's trading day.
    """
    df = load_mt5_csv(path)
    df["server_time"] = df.index
    df.index = server_to_utc(df.index, winter_offset_hours, dst_rule)
    df.index.name = "utc"
    df.attrs["tz"] = {"winter_offset_hours": winter_offset_hours, "dst_rule": dst_rule}
    return df


def daily_break_hour_server(df_server: pd.DataFrame) -> int:
    """Most common server hour at which the first bar of a day prints.

    A quick sanity check on the time-zone assumption: with a GMT+2/+3 server
    gold reopens at 01:00 server time.
    """
    first = df_server.groupby(df_server.index.date).head(1)
    return int(pd.Series(first.index.hour).mode().iloc[0])


def resample_h4(m15: pd.DataFrame) -> pd.DataFrame:
    """Rebuild MT5's H4 candles from M15 bars.

    MT5 draws H4 candles on *server* time (00:00, 04:00, ... server), so the
    resample happens on the server clock and the result is mapped back to UTC.
    ``close_time`` (UTC) is when the candle is complete; a decision at time t
    may only use candles with ``close_time <= t``.
    """
    s = m15.set_index("server_time")[PRICE_COLUMNS]
    h4 = s.resample("4h", origin="start_day").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last"}
    ).dropna()
    # last M15 bar inside each H4 bucket -> its UTC open + 15 min = H4 close
    last_bar = m15.reset_index().set_index("server_time")["utc"].resample(
        "4h", origin="start_day"
    ).last().dropna()
    h4 = h4.loc[last_bar.index]
    h4.index = pd.DatetimeIndex(last_bar.to_numpy(), name="last_m15_utc")
    bucket_start_server = last_bar.index
    # nominal close = bucket start + 4h on the server clock, converted to UTC
    tz = m15.attrs.get("tz", {"winter_offset_hours": 2, "dst_rule": "EU"})
    h4["close_time"] = server_to_utc(
        pd.DatetimeIndex(bucket_start_server) + pd.Timedelta(hours=4), **tz
    )
    return h4.reset_index(drop=True)
