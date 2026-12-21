import numpy as np
import pandas as pd
import pytest

from app.model import pipeline

LAT, LON = 35.34, 25.13


def weather(times, ghi=800.0, dni=700.0, dhi=150.0, temp_air=20.0, wind_speed=2.0):
    return pd.DataFrame(
        {"ghi": ghi, "dni": dni, "dhi": dhi, "temp_air": temp_air, "wind_speed": wind_speed},
        index=times,
    )


def test_time_offset_moves_the_sun_but_keeps_the_original_labels():
    times = pd.DatetimeIndex(["2024-06-21 10:00"], tz="UTC")

    shifted = pipeline.solar_position(times, LAT, LON, pd.Timedelta(minutes=-30))
    reference = pipeline.solar_position(times - pd.Timedelta(minutes=30), LAT, LON)

    assert shifted.index.equals(times)
    np.testing.assert_allclose(shifted["azimuth"], reference["azimuth"])
    np.testing.assert_allclose(shifted["zenith"], reference["zenith"])


def test_sun_is_due_south_at_solar_noon_in_heraklion():
    # Solar noon at 25.13 E is 12:00 - 25.13 / 15 h = 10:19:29 UTC, plus 1 min 50 s
    # equation of time on 21 June.
    times = pd.DatetimeIndex(["2024-06-21 10:21:19"], tz="UTC")

    sun = pipeline.solar_position(times, LAT, LON)

    assert sun["azimuth"].iloc[0] == pytest.approx(180, abs=1)
    assert sun["zenith"].iloc[0] == pytest.approx(LAT - 23.44, abs=0.1)


def test_flat_panel_receives_the_horizontal_irradiance():
    times = pd.DatetimeIndex(["2024-06-21 10:00"], tz="UTC")
    sun = pipeline.solar_position(times, LAT, LON)
    dni, dhi = 800.0, 120.0
    ghi = dhi + dni * np.cos(np.radians(sun["zenith"].iloc[0]))

    poa = pipeline.plane_of_array(weather(times, ghi, dni, dhi), sun, tilt=0, azimuth=180)

    assert poa["poa_global"].iloc[0] == pytest.approx(ghi, rel=1e-3)


def test_no_irradiance_on_the_panel_at_night():
    times = pd.DatetimeIndex(["2024-06-21 23:00"], tz="UTC")
    sun = pipeline.solar_position(times, LAT, LON)

    poa = pipeline.plane_of_array(weather(times, 0.0, 0.0, 0.0), sun, tilt=30, azimuth=180)

    assert poa["poa_global"].iloc[0] == 0


def test_east_roof_gets_more_sun_in_the_morning_than_west_roof():
    times = pd.DatetimeIndex(["2024-06-21 06:00"], tz="UTC")
    sun = pipeline.solar_position(times, LAT, LON)
    data = weather(times, 450.0, 600.0, 100.0)

    east = pipeline.plane_of_array(data, sun, tilt=30, azimuth=90)
    west = pipeline.plane_of_array(data, sun, tilt=30, azimuth=270)

    assert east["poa_global"].iloc[0] > west["poa_global"].iloc[0]


def test_dark_daylight_hour_gives_zero_not_nan():
    # PVGIS data has hours with the sun up but no light, where Perez would divide by zero.
    times = pd.DatetimeIndex(["2024-06-21 10:00"], tz="UTC")
    sun = pipeline.solar_position(times, LAT, LON)

    poa = pipeline.plane_of_array(weather(times, 0.0, 0.0, 0.0), sun, tilt=30, azimuth=180)

    assert poa["poa_global"].iloc[0] == pytest.approx(0, abs=1e-3)


def test_direct_sun_without_diffuse_light_is_still_counted():
    times = pd.DatetimeIndex(["2024-06-21 10:00"], tz="UTC")
    sun = pipeline.solar_position(times, LAT, LON)

    poa = pipeline.plane_of_array(weather(times, 700.0, 720.0, 0.0), sun, tilt=30, azimuth=180)

    assert 650 < poa["poa_global"].iloc[0] < 750
