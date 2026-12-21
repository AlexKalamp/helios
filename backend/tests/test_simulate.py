import dataclasses

import numpy as np
import pandas as pd
import pytest

from app.model.simulate import annual_yield, simulate
from app.model.system import PVSystem

SYSTEM = PVSystem(latitude=35.34, longitude=25.13, tilt=30, azimuth=180, kwp=5)


@pytest.fixture
def day():
    times = pd.date_range("2024-06-21", periods=24, freq="h", tz="UTC")
    elevation = np.clip(np.sin((np.arange(24) - 4) / 13 * np.pi), 0, None)
    elevation[18:] = 0
    return pd.DataFrame(
        {
            "ghi": 900 * elevation,
            "dni": 800 * elevation,
            "dhi": 100 * elevation,
            "temp_air": 25.0,
            "wind_speed": 3.0,
        },
        index=times,
    )


@pytest.fixture
def flat_year():
    """A constant 1 kW for every hour of 2023, to check the bookkeeping."""
    times = pd.date_range("2023-01-01", periods=8760, freq="h", tz="UTC")
    return pd.Series(1.0, index=times)


def test_output_is_zero_at_night_and_positive_at_midday(day):
    result = simulate(SYSTEM, day)

    assert result["ac_kw"].iloc[0] == 0
    assert 2.5 < result["ac_kw"].iloc[10] < 5


def test_output_scales_with_system_size(day):
    double = dataclasses.replace(SYSTEM, kwp=10)

    np.testing.assert_allclose(simulate(double, day)["ac_kw"], 2 * simulate(SYSTEM, day)["ac_kw"])


def test_system_losses_reduce_output(day):
    lossless = dataclasses.replace(SYSTEM, system_loss=0.0)

    ratio = simulate(SYSTEM, day)["dc_kw"].sum() / simulate(lossless, day)["dc_kw"].sum()

    assert ratio == pytest.approx(0.86)


def test_rejects_weather_with_gaps(day):
    day.loc[day.index[10], "ghi"] = np.nan

    with pytest.raises(ValueError, match="ghi"):
        simulate(SYSTEM, day)


def test_rejects_weather_without_a_timezone(day):
    with pytest.raises(ValueError, match="timezone"):
        simulate(SYSTEM, day.tz_localize(None))


def test_annual_yield_sums_hours_into_months(flat_year):
    result = annual_yield(flat_year, kwp=5)

    assert result.annual_kwh == pytest.approx(8760)
    assert result.monthly_kwh[0] == pytest.approx(31 * 24)
    assert result.monthly_kwh[1] == pytest.approx(28 * 24)
    assert len(result.monthly_kwh) == 12
    assert sum(result.monthly_kwh) == pytest.approx(result.annual_kwh)
    assert result.specific_yield == pytest.approx(8760 / 5)


def test_annual_yield_rejects_a_partial_year(flat_year):
    with pytest.raises(ValueError, match="full year"):
        annual_yield(flat_year.iloc[:5000], kwp=5)
