"""Run the whole pipeline: weather in, power and energy out. Used by Plan and Forecast."""

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
import pandas as pd

from app.model import pipeline
from app.model.system import PVSystem

WEATHER_COLUMNS = ["ghi", "dni", "dhi", "temp_air", "wind_speed"]


@dataclass(frozen=True)
class AnnualYield:
    annual_kwh: float
    monthly_kwh: list[float]  # January to December
    specific_yield: float  # kWh per kWp


def simulate(
    system: PVSystem, weather: pd.DataFrame, time_offset: pd.Timedelta = pipeline.NO_OFFSET
) -> pd.DataFrame:
    """Hourly irradiance on the panel, cell temperature, and DC/AC power in kW.

    dc_kw already includes the system losses. See pipeline.solar_position for time_offset.
    """
    check_weather(weather)
    sun = pipeline.solar_position(weather.index, system.latitude, system.longitude, time_offset)
    return power(system, weather, sun, system.tilt, system.azimuth)


def total_power(
    sides: Sequence[PVSystem], weather: pd.DataFrame, time_offset: pd.Timedelta = pipeline.NO_OFFSET
) -> pd.Series:
    """AC power of all roof sides together, in kW. Each side is simulated on its own, as if it
    had its own inverter of matching size."""
    return sum(simulate(side, weather, time_offset)["ac_kw"] for side in sides)


def power(
    system: PVSystem,
    weather: pd.DataFrame,
    sun: pd.DataFrame,
    tilt: float | np.ndarray,
    azimuth: float | np.ndarray,
) -> pd.DataFrame:
    """The pipeline after the sun position. Tilt and azimuth may differ per row."""
    poa = pipeline.plane_of_array(weather, sun, tilt, azimuth)
    cell_temp = pipeline.cell_temperature(
        poa["poa_global"], weather["temp_air"], weather["wind_speed"]
    )
    dc = pipeline.dc_power(
        pipeline.effective_irradiance(poa), cell_temp, system.kwp, system.temp_coeff
    ) * (1 - system.system_loss)
    ac = pipeline.ac_power(dc, system.kwp, system.inverter_efficiency)
    return pd.DataFrame(
        {"poa_global": poa["poa_global"], "cell_temp": cell_temp, "dc_kw": dc, "ac_kw": ac}
    )


def annual_yield(ac_kw: pd.Series, kwp: float) -> AnnualYield:
    """Add up one year of hourly power. Months are taken in UTC."""
    if len(ac_kw) not in (8760, 8784):
        raise ValueError(f"Need a full year of hourly values, got {len(ac_kw)} hours")
    # One value per hour, so kW and kWh are numerically equal.
    monthly = ac_kw.groupby(ac_kw.index.month).sum()
    annual = float(monthly.sum())
    return AnnualYield(annual, [float(v) for v in monthly], annual / kwp)


def check_weather(weather: pd.DataFrame) -> None:
    if weather.index.tz is None:
        raise ValueError("Weather index needs a timezone (UTC)")
    gaps = weather[WEATHER_COLUMNS].isna().sum()
    if gaps.any():
        raise ValueError(f"Weather has missing values: {gaps[gaps > 0].to_dict()}")
