"""PV model pipeline built on pvlib. Pure functions: no network or file access.

Weather is a DataFrame on a UTC index with columns ghi, dni, dhi (W/m²),
temp_air (°C) and wind_speed (m/s).
"""

import numpy as np
import pandas as pd
import pvlib

from app.config import default

NO_OFFSET = pd.Timedelta(0)


def solar_position(
    times: pd.DatetimeIndex,
    latitude: float,
    longitude: float,
    time_offset: pd.Timedelta = NO_OFFSET,
) -> pd.DataFrame:
    """Sun zenith and azimuth, labelled with the original times.

    Data sources label an hour differently from the moment its irradiance represents;
    time_offset is that difference (e.g. -30 min for a mean over the preceding hour).
    """
    sun = pvlib.solarposition.get_solarposition(times + time_offset, latitude, longitude)
    return pd.DataFrame(
        {"zenith": sun["apparent_zenith"].to_numpy(), "azimuth": sun["azimuth"].to_numpy()},
        index=times,
    )


def plane_of_array(
    weather: pd.DataFrame,
    sun: pd.DataFrame,
    tilt: float | np.ndarray,
    azimuth: float | np.ndarray,
    sky_model: str = "perez",
) -> pd.DataFrame:
    """Irradiance on the tilted panel, plus the angle of incidence."""
    # Perez divides by diffuse irradiance, so keep it a hair above zero.
    dhi = weather["dhi"].clip(lower=1e-6)
    irradiance = pvlib.irradiance.get_total_irradiance(
        tilt,
        azimuth,
        sun["zenith"],
        sun["azimuth"],
        weather["dni"],
        weather["ghi"],
        dhi,
        dni_extra=pvlib.irradiance.get_extra_radiation(weather.index),
        airmass=pvlib.atmosphere.get_relative_airmass(sun["zenith"]),
        albedo=default("albedo"),
        model=sky_model,
    )
    poa = irradiance[["poa_direct", "poa_diffuse", "poa_global"]]
    # Perez is undefined once the sun is below the horizon; count those hours as dark.
    poa = poa.where(sun["zenith"] < 90, 0.0)
    return poa.assign(aoi=pvlib.irradiance.aoi(tilt, azimuth, sun["zenith"], sun["azimuth"]))


def effective_irradiance(poa: pd.DataFrame) -> pd.Series:
    """Irradiance that reaches the cells after reflection off the panel glass."""
    direct_transmission = pvlib.iam.physical(poa["aoi"], n=default("glass_refractive_index"))
    return poa["poa_direct"] * direct_transmission + poa["poa_diffuse"] * default(
        "diffuse_transmission"
    )


def cell_temperature(
    poa_global: pd.Series, temp_air: pd.Series, wind_speed: pd.Series
) -> pd.Series:
    """Cell temperature in °C (Faiman model). Uses the 10 m wind speed as is."""
    return pvlib.temperature.faiman(
        poa_global, temp_air, wind_speed, u0=default("faiman_u0"), u1=default("faiman_u1")
    )


def dc_power(
    irradiance: pd.Series, cell_temp: pd.Series, kwp: float, temp_coeff: float
) -> pd.Series:
    """Panel output in kW before any losses (PVWatts)."""
    return pvlib.pvsystem.pvwatts_dc(irradiance, cell_temp, kwp, temp_coeff)


def ac_power(dc_kw: pd.Series, kwp: float, inverter_efficiency: float) -> pd.Series:
    """Inverter output in kW (PVWatts), clipped at the inverter's AC rating."""
    dc_rating = kwp * default("inverter_ac_ratio") / inverter_efficiency
    return pvlib.inverter.pvwatts(dc_kw, dc_rating, inverter_efficiency)
