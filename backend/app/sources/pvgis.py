"""PVGIS client (European Commission, Joint Research Centre).

Server-side only: PVGIS does not allow calls from the browser.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, TypeVar

import httpx
import pandas as pd

from app import config
from app.model.system import PVSystem
from app.sources.cache import JsonCache
from app.sources.fetch import (
    NoDataHereError,
    RequestRejectedError,
    SourceUnavailableError,
    get_with_retries,
)

T = TypeVar("T")

WEATHER_COLUMNS = {
    "G(h)": "ghi",
    "Gb(n)": "dni",
    "Gd(h)": "dhi",
    "T2m": "temp_air",
    "WS10m": "wind_speed",
}


@dataclass(frozen=True)
class TypicalYear:
    """Typical meteorological year: each month comes from a real, representative year."""

    weather: pd.DataFrame
    time_offset: pd.Timedelta  # moment of the satellite image relative to the hour label
    radiation_db: str
    year_min: int
    year_max: int


@dataclass(frozen=True)
class PvcalcResult:
    annual_kwh: float
    annual_sd_kwh: float  # year-to-year standard deviation
    monthly_kwh: list[float]


class PvgisClient:
    def __init__(
        self,
        cache: JsonCache | None = None,
        http: httpx.Client | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._cache = cache or JsonCache(config.CACHE_DIR, config.PVGIS_CACHE_MAX_AGE_S)
        self._http = http or httpx.Client(timeout=config.REQUEST_TIMEOUT_S)
        self._sleep = sleep

    def tmy(self, latitude: float, longitude: float) -> TypicalYear:
        """Hourly weather for a typical year."""
        return self._fetch("tmy", _coordinates(latitude, longitude), parse_tmy)

    def pvcalc(self, system: PVSystem) -> PvcalcResult:
        """PVGIS's own estimate for the system, for cross-checking ours."""
        params = {
            **_coordinates(system.latitude, system.longitude),
            # Output is proportional to size, so ask for 1 kWp and share the cache entry.
            "peakpower": 1,
            "loss": round(100 * system.total_loss, 2),
            "angle": float(system.tilt),
            "aspect": float(system.azimuth - 180),  # PVGIS counts from south
        }
        per_kwp = self._fetch("PVcalc", params, _parse_pvcalc)
        return PvcalcResult(
            annual_kwh=per_kwp.annual_kwh * system.kwp,
            annual_sd_kwh=per_kwp.annual_sd_kwh * system.kwp,
            monthly_kwh=[value * system.kwp for value in per_kwp.monthly_kwh],
        )

    def _fetch(self, tool: str, params: dict[str, Any], parse: Callable[[Any], T]) -> T:
        params = {**params, "outputformat": "json"}
        url = f"{config.PVGIS_URL}/{tool}"
        key = {"url": url, **params}
        cached = self._cache.get(tool, key)
        if cached is not None:
            return parse(cached)

        response = get_with_retries(self._http, url, params, "PVGIS", self._sleep)
        if not response.is_success:
            raise _request_error(response)
        try:
            body = response.json()
            result = parse(body)
        except (ValueError, KeyError, TypeError) as error:
            raise SourceUnavailableError("PVGIS sent an unexpected response") from error
        # Only stored once it has parsed, so a bad response is never cached.
        self._cache.put(tool, key, body)
        return result


def _coordinates(latitude: float, longitude: float) -> dict[str, float]:
    decimals = config.PVGIS_COORD_DECIMALS
    return {"lat": round(latitude, decimals), "lon": round(longitude, decimals)}


def _request_error(response: httpx.Response) -> RequestRejectedError:
    try:
        message = str(response.json()["message"])
    except (ValueError, KeyError, TypeError):
        message = f"PVGIS rejected the request (HTTP {response.status_code})"
    if "over the sea" in message:
        return NoDataHereError(message)
    return RequestRejectedError(message)


def parse_tmy(body: Any) -> TypicalYear:
    hours = pd.DataFrame(body["outputs"]["tmy_hourly"])
    index = pd.DatetimeIndex(pd.to_datetime(hours["time(UTC)"], format="%Y%m%d:%H%M", utc=True))
    weather = hours[list(WEATHER_COLUMNS)].rename(columns=WEATHER_COLUMNS).astype(float)
    source = body["inputs"]["meteo_data"]
    return TypicalYear(
        weather=weather.set_index(index.rename("time")),
        time_offset=pd.Timedelta(hours=body["inputs"]["location"]["irradiance_time_offset"]),
        radiation_db=source["radiation_db"],
        year_min=source["year_min"],
        year_max=source["year_max"],
    )


def _parse_pvcalc(body: Any) -> PvcalcResult:
    outputs = body["outputs"]
    totals = outputs["totals"]["fixed"]
    return PvcalcResult(
        annual_kwh=totals["E_y"],
        annual_sd_kwh=totals["SD_y"],
        monthly_kwh=[month["E_m"] for month in outputs["monthly"]["fixed"]],
    )
