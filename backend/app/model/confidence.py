"""How far a daily forecast may be off, from the errors measured in analysis/."""

import pandas as pd
import pvlib

from app.config import CLEAR_FROM, CLOUDY_BELOW, FORECAST_RANGES
from app.model import pipeline


def daily_clearness(
    weather: pd.DataFrame,
    latitude: float,
    longitude: float,
    time_offset: pd.Timedelta,
    timezone: str,
) -> pd.Series:
    """Per local day, the light on the ground as a share of a cloudless day (Haurwitz)."""
    sun = pipeline.solar_position(weather.index, latitude, longitude, time_offset)
    clear_sky = pvlib.clearsky.haurwitz(sun["zenith"])["ghi"]
    days = weather.index.tz_convert(timezone).date
    return weather["ghi"].groupby(days).sum() / clear_sky.groupby(days).sum()


def day_type(clearness: float) -> str:
    if clearness >= CLEAR_FROM:
        return "clear"
    if clearness >= CLOUDY_BELOW:
        return "mixed"
    return "cloudy"  # also when there is no sun at all and the share is undefined


def energy_range(energy_kwh: float, clearness: float, days_ahead: int) -> tuple[float, float]:
    """The range that held the outcome on 8 of 10 past days like this one."""
    low, high = FORECAST_RANGES[max(days_ahead, 1)][day_type(clearness)]
    return energy_kwh * low, energy_kwh * high
