from datetime import UTC, date, datetime

import pandas as pd
import pytest

from app.model.outlook import daily_outlook, next_days

ATHENS = "Europe/Athens"
MORNING = datetime(2026, 6, 1, 3, 0, tzinfo=UTC)  # 06:00 in Athens


def hours(start, count, power=0.0):
    return pd.Series(power, index=pd.date_range(start, periods=count, freq="h", tz="UTC"))


def day_with(values, start="2026-05-31 21:00"):
    """One Athens day (midnight = 21:00 UTC the day before) with power at the given local hours."""
    power = hours(start, 24)
    for local_hour, kw in values.items():
        power.iloc[local_hour] = kw
    return power


def local(day):
    return (
        day.best_start.astimezone(tz(ATHENS)).hour,
        day.best_end.astimezone(tz(ATHENS)).hour,
    )


def tz(name):
    from zoneinfo import ZoneInfo

    return ZoneInfo(name)


def test_best_hours_are_the_three_sunniest_in_a_row():
    power = day_with({9: 1.0, 10: 2.0, 11: 3.0, 12: 4.0, 13: 3.5, 14: 1.0})

    (day,) = daily_outlook(power, ATHENS, MORNING, kwp=5)

    assert day.date == date(2026, 6, 1)
    assert day.energy_kwh == pytest.approx(14.5)
    assert local(day) == (11, 14)


def test_equal_windows_go_to_the_earliest():
    power = day_with({hour: 3.0 for hour in range(9, 17)})

    (day,) = daily_outlook(power, ATHENS, MORNING, kwp=5)

    assert local(day) == (9, 12)


def test_no_best_hours_on_a_dark_day():
    # Under 10 % of the 5 kWp rating there is not enough to run an appliance.
    power = day_with({hour: 0.3 for hour in range(9, 17)})

    (day,) = daily_outlook(power, ATHENS, MORNING, kwp=5)

    assert day.energy_kwh == pytest.approx(2.4)
    assert day.best_start is None and day.best_end is None


def test_best_hours_today_are_still_ahead():
    power = day_with({10: 4.0, 11: 4.0, 12: 4.0, 13: 3.0, 14: 3.0, 15: 3.0})
    just_after_noon = datetime(2026, 6, 1, 9, 20, tzinfo=UTC)  # 12:20 in Athens

    (day,) = daily_outlook(power, ATHENS, just_after_noon, kwp=5)

    assert local(day) == (13, 16)
    assert day.energy_kwh == pytest.approx(21)  # the whole day still counts


def test_no_best_hours_once_the_sun_has_gone():
    power = day_with({10: 4.0, 11: 4.0, 12: 4.0})
    evening = datetime(2026, 6, 1, 17, 0, tzinfo=UTC)

    (day,) = daily_outlook(power, ATHENS, evening, kwp=5)

    assert day.best_start is None


def test_next_days_starts_at_local_midnight():
    data = hours("2026-05-30 21:00", 24 * 9)

    week = next_days(data, ATHENS, MORNING, days=7)

    assert len(week) == 7 * 24
    assert week.index[0] == pd.Timestamp("2026-05-31 21:00", tz="UTC")


@pytest.mark.parametrize(
    ("now", "start", "expected_hours"),
    [
        # Clocks go forward on 28 March 2027 and back on 25 October 2026.
        (datetime(2027, 3, 26, 9, tzinfo=UTC), "2027-03-25 22:00", 7 * 24 - 1),
        (datetime(2026, 10, 23, 9, tzinfo=UTC), "2026-10-22 21:00", 7 * 24 + 1),
    ],
)
def test_clock_changes_make_a_23_or_25_hour_day(now, start, expected_hours):
    week = next_days(hours(start, 24 * 9), ATHENS, now, days=7)

    assert len(week) == expected_hours
    assert len(daily_outlook(week, ATHENS, now, kwp=5)) == 7


def test_next_days_rejects_a_forecast_that_is_too_short():
    with pytest.raises(ValueError, match="does not cover"):
        next_days(hours("2026-05-31 21:00", 24 * 5), ATHENS, MORNING, days=7)
