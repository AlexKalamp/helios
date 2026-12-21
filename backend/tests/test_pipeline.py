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


def poa_frame(direct, diffuse, aoi):
    return pd.DataFrame(
        {
            "poa_direct": [direct],
            "poa_diffuse": [diffuse],
            "poa_global": [direct + diffuse],
            "aoi": [aoi],
        }
    )


def test_head_on_light_only_loses_the_diffuse_reflection():
    effective = pipeline.effective_irradiance(poa_frame(800.0, 100.0, aoi=0.0))

    assert effective.iloc[0] == pytest.approx(800 + 0.95 * 100)


def test_reflection_grows_at_grazing_angles():
    grazing = pipeline.effective_irradiance(poa_frame(800.0, 0.0, aoi=80.0)).iloc[0]
    steep = pipeline.effective_irradiance(poa_frame(800.0, 0.0, aoi=30.0)).iloc[0]

    assert grazing < 0.8 * 800
    assert steep > 0.98 * 800


def test_cell_temperature_matches_hand_calculation():
    # Faiman: 20 + 800 / (25 + 6.84 * 2) = 40.68 °C
    result = pipeline.cell_temperature(pd.Series([800.0]), pd.Series([20.0]), pd.Series([2.0]))

    assert result.iloc[0] == pytest.approx(40.68, abs=0.01)


def test_dc_power_is_the_rating_at_standard_test_conditions():
    result = pipeline.dc_power(pd.Series([1000.0]), pd.Series([25.0]), kwp=5, temp_coeff=-0.004)

    assert result.iloc[0] == pytest.approx(5.0)


def test_dc_power_drops_when_the_cell_is_hot():
    # 25 °C above reference at -0.4 %/°C is a 10 % drop.
    result = pipeline.dc_power(pd.Series([1000.0]), pd.Series([50.0]), kwp=5, temp_coeff=-0.004)

    assert result.iloc[0] == pytest.approx(4.5)


def test_ac_power_at_full_load_uses_the_nominal_efficiency():
    # 5 kW AC inverter: full load is 5 / 0.96 kW of DC.
    result = pipeline.ac_power(pd.Series([5 / 0.96]), kwp=5, inverter_efficiency=0.96)

    assert result.iloc[0] == pytest.approx(5.0)


def test_ac_power_is_clipped_at_the_inverter_rating():
    result = pipeline.ac_power(pd.Series([7.0]), kwp=5, inverter_efficiency=0.96)

    assert result.iloc[0] == pytest.approx(5.0)


def test_ac_power_is_zero_without_dc():
    result = pipeline.ac_power(pd.Series([0.0]), kwp=5, inverter_efficiency=0.96)

    assert result.iloc[0] == 0
