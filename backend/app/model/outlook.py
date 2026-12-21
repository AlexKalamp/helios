"""Sums a power forecast into local days and finds the best hours for heavy appliances."""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import TypeVar
from zoneinfo import ZoneInfo

import pandas as pd

from app.config import BEST_HOURS_COUNT, BEST_HOURS_MIN_SHARE

Hourly = TypeVar("Hourly", pd.Series, pd.DataFrame)
HOUR = pd.Timedelta(hours=1)


@dataclass(frozen=True)
class DayOutlook:
    date: date
    energy_kwh: float
    best_start: datetime | None  # None when there is no good time left that day
    best_end: datetime | None


def next_days(data: Hourly, timezone: str, now: datetime, days: int) -> Hourly:
    """The hours from local midnight today up to local midnight after the last day."""
    zone = ZoneInfo(timezone)
    today = now.astimezone(zone).date()
    start = pd.Timestamp(today, tz=zone)
    end = pd.Timestamp(today + timedelta(days=days), tz=zone)
    selected = data[(data.index >= start) & (data.index < end)]
    # Not simply 24 x days: a clock change makes a day 23 or 25 hours long.
    if len(selected) != (end - start) / HOUR:
        raise ValueError(f"The forecast does not cover the next {days} days")
    return selected


def daily_outlook(ac_kw: pd.Series, timezone: str, now: datetime, kwp: float) -> list[DayOutlook]:
    """One entry per local day. ac_kw is hourly, labelled by the start of each hour."""
    days = ac_kw.groupby(ac_kw.index.tz_convert(timezone).date)
    return [_outlook(day, hours, now, kwp) for day, hours in days]


def _outlook(day: date, hours: pd.Series, now: datetime, kwp: float) -> DayOutlook:
    start = _best_start(hours[hours.index >= pd.Timestamp(now)], kwp)
    end = None if start is None else start + BEST_HOURS_COUNT * HOUR
    return DayOutlook(
        date=day,
        energy_kwh=float(hours.sum()),  # one value per hour, so kW and kWh are equal
        best_start=None if start is None else start.to_pydatetime(),
        best_end=None if end is None else end.to_pydatetime(),
    )


def _best_start(hours: pd.Series, kwp: float) -> pd.Timestamp | None:
    windows = hours.rolling(BEST_HOURS_COUNT).mean().dropna()
    if windows.empty or windows.max() < BEST_HOURS_MIN_SHARE * kwp:
        return None
    # idxmax gives the first of equal windows, labelled by its last hour.
    return windows.idxmax() - (BEST_HOURS_COUNT - 1) * HOUR
