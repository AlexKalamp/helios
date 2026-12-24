import numpy as np
import pandas as pd
import pytest

from app.model.household import HOURS, REFERENCE_LONGITUDE, household_load
from app.sources.household import load_profile


def year(start="2023-01-01", hours=HOURS):
    return pd.date_range(start, periods=hours, freq="h", tz="UTC")


def spike(hour):
    shares = np.zeros(HOURS)
    shares[hour] = 1
    return shares


def test_spreads_the_yearly_use_over_the_profile():
    load = household_load(year(), 38, REFERENCE_LONGITUDE, load_profile(), 4000)

    assert load.sum() == pytest.approx(4000)
    assert (load >= 0).all()


def test_people_further_east_get_up_earlier_in_utc():
    load = household_load(year(), 38, REFERENCE_LONGITUDE + 30, spike(100), 1)
    assert load.argmax() == 98


def test_seasons_are_swapped_in_the_south():
    load = household_load(year(), -38, REFERENCE_LONGITUDE, spike(12), 1)
    assert load.argmax() == 182 * 24 + 12 + 24  # 365 days do not halve evenly


def test_follows_the_calendar_when_months_come_from_different_years():
    # PVGIS builds a typical year from real months, some of them from leap years.
    january = year("2016-01-01", 31 * 24)
    march = year("2020-03-01", 31 * 24)

    load = household_load(january.append(march), 38, REFERENCE_LONGITUDE, spike(59 * 24), 1)

    assert load.argmax() == 31 * 24


def test_the_stored_profile_is_a_whole_year_that_adds_up_to_one():
    profile = load_profile()
    assert len(profile) == HOURS
    assert profile.sum() == pytest.approx(1)
    assert (profile > 0).all()
