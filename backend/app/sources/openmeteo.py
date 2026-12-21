"""Open-Meteo forecast client. Data licence: CC BY 4.0."""

import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import httpx
import pandas as pd

from app import config
from app.sources.cache import JsonCache
from app.sources.fetch import RequestRejectedError, SourceUnavailableError, get_with_retries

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


@dataclass(frozen=True)
class Forecast:
    weather: pd.DataFrame  # each row is the hour starting at its label
    time_offset: pd.Timedelta  # middle of the hour, where the sun position is taken
    timezone: str
    retrieved_at: datetime


class OpenMeteoClient:
    def __init__(
        self,
        cache: JsonCache | None = None,
        http: httpx.Client | None = None,
        sleep: Callable[[float], None] = time.sleep,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._cache = cache or JsonCache(config.CACHE_DIR, config.FORECAST_CACHE_MAX_AGE_S)
        self._http = http or httpx.Client(timeout=config.REQUEST_TIMEOUT_S)
        self._sleep = sleep
        self._now = now

    def forecast(self, latitude: float, longitude: float) -> Forecast:
        """Hourly weather from yesterday to more than a week ahead."""
        params = {
            "latitude": round(latitude, config.FORECAST_COORD_DECIMALS),
            "longitude": round(longitude, config.FORECAST_COORD_DECIMALS),
            "hourly": ",".join([*RADIATION, *INSTANT]),
            # Open-Meteo starts its days at a fixed UTC offset and ignores clock changes.
            # A spare day on both sides lets us cut the real local days ourselves.
            "past_days": 1,
            "forecast_days": config.FORECAST_DAYS + 2,
            "timezone": "auto",
            "timeformat": "unixtime",
            "wind_speed_unit": "ms",
        }
        entry = self._cache.get("forecast", params)
        if entry is not None:
            return _parse(entry)

        response = get_with_retries(
            self._http, config.OPEN_METEO_URL, params, "Open-Meteo", self._sleep
        )
        try:
            body = response.json()
            if not response.is_success:
                raise RequestRejectedError(str(body["reason"]))
            entry = {"retrieved_at": self._now().isoformat(), "body": body}
            result = _parse(entry)
        except (ValueError, KeyError, TypeError) as error:
            raise SourceUnavailableError("Open-Meteo sent an unexpected response") from error
        self._cache.put("forecast", params, entry)
        return result


def _parse(entry: Any) -> Forecast:
    body = entry["body"]
    hourly = body["hourly"]
    labels = pd.DatetimeIndex(pd.to_datetime(hourly["time"], unit="s", utc=True))
    data = pd.DataFrame(
        {name: hourly[name] for name in [*RADIATION, *INSTANT]}, index=labels, dtype=float
    )
    if data.isna().any().any():
        raise ValueError("Forecast has missing values")
    # Radiation is the mean of the hour before its label. The other values are for the
    # moment of the label, so the mean of both ends stands for the hour in between.
    data[list(INSTANT)] = data[list(INSTANT)].rolling(2).mean()
    data["cloud_cover"] /= 100
    weather = data.rename(columns=RADIATION | INSTANT).iloc[1:]
    weather.index = weather.index - pd.Timedelta(hours=1)
    return Forecast(
        weather=weather,
        time_offset=pd.Timedelta(minutes=30),
        timezone=body["timezone"],
        retrieved_at=datetime.fromisoformat(entry["retrieved_at"]),
    )
