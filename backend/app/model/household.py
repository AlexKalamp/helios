"""How much electricity a household uses in each hour of the year."""

import numpy as np
import pandas as pd

HOURS = 8760
# The profile is from mainland Spain; this is Madrid.
REFERENCE_LONGITUDE = -3.7


def household_load(
    times: pd.DatetimeIndex,
    latitude: float,
    longitude: float,
    profile: np.ndarray,
    annual_kwh: float,
) -> np.ndarray:
    """kWh for each hour. profile: share of the year's use per UTC hour, from 1 January.

    People are assumed to live by the sun as they do in Spain. That needs no time zones,
    and puts Greek evenings two hours earlier in UTC. South of the equator the seasons swap.
    """
    # Years with 29 February count it as another 28 February.
    leap = times.is_leap_year & (times.day_of_year > 59)
    hour = (times.day_of_year - 1 - leap) * 24 + times.hour
    shift = round((longitude - REFERENCE_LONGITUDE) / 15)
    if latitude < 0:
        shift += 182 * 24  # whole weeks, so weekends stay weekends
    return profile[(np.asarray(hour) + shift) % HOURS] * annual_kwh
