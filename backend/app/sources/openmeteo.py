"""Open-Meteo forecasts. Data licence: CC BY 4.0.

The visitor's browser fetches them: Open-Meteo limits use per internet address, and the
free host shares its address with many other apps. This module says what to ask for and
turns the answer into weather for the model, after checking it.
"""

from dataclasses import dataclass
from typing import Any
from zoneinfo import ZoneInfo

import pandas as pd

from app import config
from app.sources.fetch import SourceUnavailableError

RADIATION = {
    "shortwave_radiation": "ghi",
    "direct_normal_irradiance": "dni",
    "diffuse_radiation": "dhi",
}
INSTANT = {
    "temperature_2m": "temp_air",
    "wind_speed_10m": "wind_speed",
    "cloud_cover": "cloud_cover",
}
# Generous physical limits; anything outside is not weather on Earth.
LIMITS = {
    "shortwave_radiation": (0, 1600),
    "direct_normal_irradiance": (0, 1600),
    "diffuse_radiation": (0, 1600),
    "temperature_2m": (-100, 70),
    "wind_speed_10m": (0, 150),
    "cloud_cover": (0, 100),
}


@dataclass(frozen=True)
class Forecast:
    weather: pd.DataFrame  # each row is the hour starting at its label
    time_offset: pd.Timedelta  # middle of the hour, where the sun position is taken


def forecast_request() -> dict[str, Any]:
    """The request for the browser to make, apart from the coordinates."""
    return {
        "url": config.OPEN_METEO_URL,
        "params": {
            "hourly": ",".join([*RADIATION, *INSTANT]),
            # Open-Meteo starts its days at a fixed UTC offset and ignores clock changes.
            # A spare day on both sides lets us cut the real local days ourselves.
            "past_days": 1,
            "forecast_days": config.FORECAST_DAYS + 2,
            "timezone": "auto",
            "timeformat": "unixtime",
            "wind_speed_unit": "ms",
        },
        "coord_decimals": config.FORECAST_COORD_DECIMALS,
        "max_age_s": config.FORECAST_MAX_AGE_S,
    }


def parse_forecast(timezone: str, hourly: dict[str, list[float | None]]) -> Forecast:
    """Check and convert an answer that came through a browser."""
    try:
        ZoneInfo(timezone)
        weather = _weather(hourly)
    except (ValueError, KeyError, TypeError, OverflowError, OSError) as error:
        raise SourceUnavailableError("The weather forecast is incomplete or damaged") from error
    return Forecast(weather=weather, time_offset=pd.Timedelta(minutes=30))


def _weather(hourly: dict[str, list[float | None]]) -> pd.DataFrame:
    labels = pd.DatetimeIndex(pd.to_datetime(hourly["time"], unit="s", utc=True))
    if len(labels) < 2 or (labels[1:] - labels[:-1] != pd.Timedelta(hours=1)).any():
        raise ValueError("The forecast is not hourly")
    # pandas would quietly repeat a single value for every hour.
    if any(len(hourly[name]) != len(labels) for name in LIMITS):
        raise ValueError("The columns differ in length")
    data = pd.DataFrame({name: hourly[name] for name in LIMITS}, index=labels, dtype=float)
    for name, (low, high) in LIMITS.items():
        # Also false for missing values.
        if not data[name].between(low, high).all():
            raise ValueError(f"{name} has missing or impossible values")
    # Radiation is the mean of the hour before its label. The other values are for the
    # moment of the label, so the mean of both ends stands for the hour in between.
    data[list(INSTANT)] = data[list(INSTANT)].rolling(2).mean()
    data["cloud_cover"] /= 100
    weather = data.rename(columns=RADIATION | INSTANT).iloc[1:]
    return weather.set_axis(weather.index - pd.Timedelta(hours=1))
