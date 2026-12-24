import pandas as pd
import pytest

from app.config import FORECAST_DAYS, FORECAST_RANGES
from app.model.confidence import daily_clearness, day_type, energy_range
from app.model.outlook import next_days

ATHENS = "Europe/Athens"
HALF_HOUR = pd.Timedelta(minutes=30)


def summer_day(share_of_clear: float) -> pd.DataFrame:
    import pvlib

    hours = pd.date_range("2026-06-20 21:00", periods=24, freq="h", tz="UTC")
    sun = pvlib.solarposition.get_solarposition(hours + HALF_HOUR, 35.34, 25.13)
    clear = pvlib.clearsky.haurwitz(sun["apparent_zenith"])["ghi"]
    return pd.DataFrame({"ghi": share_of_clear * clear.to_numpy()}, index=hours)


@pytest.mark.parametrize("share", [1.0, 0.5])
def test_clearness_is_the_share_of_clear_sky_light(share):
    clearness = daily_clearness(summer_day(share), 35.34, 25.13, HALF_HOUR, ATHENS)

    assert list(clearness.index) == [pd.Timestamp("2026-06-21").date()]
    assert clearness.iloc[0] == pytest.approx(share)


def test_a_day_without_sun_has_no_clearness_but_a_type():
    hours = pd.date_range("2026-12-21", periods=24, freq="h", tz="UTC")
    polar_night = pd.DataFrame({"ghi": 0.0}, index=hours)

    clearness = daily_clearness(polar_night, 80, 20, HALF_HOUR, "UTC")

    assert day_type(clearness.iloc[0]) == "cloudy"


@pytest.mark.parametrize(
    ("clearness", "expected"),
    [(1.0, "clear"), (0.9, "clear"), (0.89, "mixed"), (0.6, "mixed"), (0.59, "cloudy")],
)
def test_day_types(clearness, expected):
    assert day_type(clearness) == expected


def test_range_scales_with_the_forecast():
    low, high = FORECAST_RANGES[3]["mixed"]

    assert energy_range(20.0, 0.7, days_ahead=3) == pytest.approx((20 * low, 20 * high))


def test_today_uses_the_one_day_range():
    assert energy_range(20.0, 0.7, days_ahead=0) == energy_range(20.0, 0.7, days_ahead=1)


def test_there_is_a_sensible_range_for_every_day_shown():
    assert set(FORECAST_RANGES) == set(range(1, FORECAST_DAYS))
    for ranges in FORECAST_RANGES.values():
        assert set(ranges) == {"clear", "mixed", "cloudy"}
        for low, high in ranges.values():
            assert 0 <= low < 1 < high


def test_clearness_covers_the_days_that_are_shown():
    hours = pd.date_range("2026-03-26", periods=24 * 9, freq="h", tz="UTC")
    now = pd.Timestamp("2026-03-27 08:00", tz="UTC").to_pydatetime()
    week = next_days(pd.DataFrame({"ghi": 100.0}, index=hours), ATHENS, now, 7)

    assert len(daily_clearness(week, 35.34, 25.13, HALF_HOUR, ATHENS)) == 7
