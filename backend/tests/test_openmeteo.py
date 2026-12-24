import json
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
import pytest

from app.model import pipeline
from app.sources.fetch import SourceUnavailableError
from app.sources.openmeteo import forecast_request, parse_forecast

FIXTURES = Path(__file__).parent / "fixtures"
FORECAST = json.loads((FIXTURES / "openmeteo_forecast_heraklion.json").read_text())
HOURLY = FORECAST["hourly"]


def parse(timezone="Europe/Athens", **hourly):
    return parse_forecast(timezone, {**HOURLY, **hourly})


def changed(name, value, position=40):
    values = [*HOURLY[name]]
    values[position] = value
    return {name: values}


def test_hours_are_labelled_by_their_start():
    # Open-Meteo's 11:00 radiation value is the mean of 10:00 to 11:00.
    position = HOURLY["time"].index(int(datetime(2026, 12, 21, 11, tzinfo=UTC).timestamp()))

    forecast = parse()
    row = forecast.weather.loc["2026-12-21 10:00+00:00"]

    assert row["ghi"] == HOURLY["shortwave_radiation"][position]
    assert row["dni"] == HOURLY["direct_normal_irradiance"][position]
    assert row["dhi"] == HOURLY["diffuse_radiation"][position]
    assert forecast.time_offset == pd.Timedelta(minutes=30)


def test_instant_values_are_averaged_over_the_hour():
    temperatures, clouds = HOURLY["temperature_2m"], HOURLY["cloud_cover"]

    first = parse().weather.iloc[0]

    assert first["temp_air"] == pytest.approx((temperatures[0] + temperatures[1]) / 2)
    assert first["cloud_cover"] == pytest.approx((clouds[0] + clouds[1]) / 200)


def test_the_request_asks_for_what_the_parser_needs():
    request = forecast_request()

    assert request["url"].startswith("https://api.open-meteo.com/")
    assert set(request["params"]["hourly"].split(",")) < set(HOURLY)
    assert request["params"]["wind_speed_unit"] == "ms"
    assert request["params"]["timezone"] == "auto"
    assert request["params"]["timeformat"] == "unixtime"


# The weather arrives through the visitor's browser, so nothing about it can be trusted.
@pytest.mark.parametrize(
    "bad",
    [
        changed("shortwave_radiation", None),
        changed("shortwave_radiation", 5000.0),
        changed("diffuse_radiation", -50.0),
        changed("temperature_2m", 400.0),
        changed("wind_speed_10m", float("nan")),
        changed("cloud_cover", 300.0),
        changed("time", HOURLY["time"][40] + 60),
        changed("time", 10**30),
        {"time": HOURLY["time"][:-1]},
        {"time": [], **{name: [] for name in HOURLY if name != "time"}},
        {"cloud_cover": [10.0]},
        {"timezone": "Not/AZone"},
        {"timezone": "../../etc/passwd"},
    ],
)
def test_unusable_weather_is_refused(bad):
    with pytest.raises(SourceUnavailableError):
        parse(**bad)


def test_a_missing_column_is_refused():
    hourly = {name: values for name, values in HOURLY.items() if name != "cloud_cover"}

    with pytest.raises(SourceUnavailableError):
        parse_forecast("Europe/Athens", hourly)


def test_tilted_irradiance_matches_open_meteo_under_its_sky_model():
    # Open-Meteo's own tilted irradiance (in the fixture for 30°, south) assumes a uniformly
    # bright sky. With the same assumption ours must agree, which checks timing and geometry.
    forecast = parse()
    sun = pipeline.solar_position(forecast.weather.index, 35.34, 25.13, forecast.time_offset)
    theirs = sum(HOURLY["global_tilted_irradiance"][1:])

    def total(**options):
        poa = pipeline.plane_of_array(forecast.weather, sun, tilt=30, azimuth=180, **options)
        return poa["poa_global"].sum()

    assert total(sky_model="isotropic") == pytest.approx(theirs, rel=0.005)
    # Perez, our default, adds the brighter sky around the sun: 9 % in this December week.
    assert 1.05 < total() / theirs < 1.12
