import json
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pandas as pd
import pytest

from app.model import pipeline
from app.sources.cache import JsonCache
from app.sources.fetch import RequestRejectedError, SourceUnavailableError
from app.sources.openmeteo import OpenMeteoClient

FIXTURES = Path(__file__).parent / "fixtures"
FORECAST = json.loads((FIXTURES / "openmeteo_forecast_heraklion.json").read_text())
NOW = datetime(2026, 12, 21, 18, 0, tzinfo=UTC)


@pytest.fixture
def make_client(tmp_path):
    def make(*replies):
        queue, requests = list(replies), []

        def server(request):
            requests.append(request)
            return queue.pop(0)

        client = OpenMeteoClient(
            cache=JsonCache(tmp_path, max_age_s=3600),
            http=httpx.Client(transport=httpx.MockTransport(server)),
            sleep=lambda seconds: None,
            now=lambda: NOW,
        )
        return client, requests

    return make


def ok(**hourly):
    return httpx.Response(200, json={**FORECAST, "hourly": {**FORECAST["hourly"], **hourly}})


def test_hours_are_labelled_by_their_start(make_client):
    # Open-Meteo's 11:00 radiation value is the mean of 10:00 to 11:00.
    client, _ = make_client(ok())
    position = FORECAST["hourly"]["time"].index(
        int(datetime(2026, 12, 21, 11, tzinfo=UTC).timestamp())
    )

    forecast = client.forecast(35.34, 25.13)
    row = forecast.weather.loc["2026-12-21 10:00+00:00"]

    assert row["ghi"] == FORECAST["hourly"]["shortwave_radiation"][position]
    assert row["dni"] == FORECAST["hourly"]["direct_normal_irradiance"][position]
    assert row["dhi"] == FORECAST["hourly"]["diffuse_radiation"][position]
    assert forecast.time_offset == pd.Timedelta(minutes=30)


def test_instant_values_are_averaged_over_the_hour(make_client):
    client, _ = make_client(ok())
    temperatures = FORECAST["hourly"]["temperature_2m"]
    clouds = FORECAST["hourly"]["cloud_cover"]

    first = client.forecast(35.34, 25.13).weather.iloc[0]

    assert first["temp_air"] == pytest.approx((temperatures[0] + temperatures[1]) / 2)
    assert first["cloud_cover"] == pytest.approx((clouds[0] + clouds[1]) / 200)


def test_reports_time_zone_and_retrieval_time(make_client):
    client, _ = make_client(ok())

    forecast = client.forecast(35.34, 25.13)

    assert forecast.timezone == "Europe/Athens"
    assert forecast.retrieved_at == NOW


def test_asks_for_metres_per_second_and_the_local_day(make_client):
    client, requests = make_client(ok())

    client.forecast(35.341234, 25.129)

    params = requests[0].url.params
    assert params["wind_speed_unit"] == "ms"
    assert params["timezone"] == "auto"
    assert params["timeformat"] == "unixtime"
    assert (params["latitude"], params["longitude"]) == ("35.34", "25.13")


def test_cached_forecast_keeps_its_original_retrieval_time(make_client, tmp_path):
    client, requests = make_client(ok())
    client.forecast(35.34, 25.13)
    client._now = lambda: datetime(2026, 12, 21, 18, 40, tzinfo=UTC)

    again = client.forecast(35.34, 25.13)

    assert len(requests) == 1
    assert again.retrieved_at == NOW


def test_missing_values_are_reported_as_unavailable(make_client):
    gap = [*FORECAST["hourly"]["shortwave_radiation"]]
    gap[40] = None
    client, _ = make_client(ok(shortwave_radiation=gap))

    with pytest.raises(SourceUnavailableError):
        client.forecast(35.34, 25.13)


def test_rejection_keeps_the_reason(make_client):
    client, _ = make_client(httpx.Response(400, json={"error": True, "reason": "Bad latitude"}))

    with pytest.raises(RequestRejectedError, match="Bad latitude"):
        client.forecast(35.34, 25.13)


def test_tilted_irradiance_matches_open_meteo_under_its_sky_model(make_client):
    # Open-Meteo's own tilted irradiance (in the fixture for 30°, south) assumes a uniformly
    # bright sky. With the same assumption ours must agree, which checks timing and geometry.
    client, _ = make_client(ok())
    forecast = client.forecast(35.34, 25.13)
    sun = pipeline.solar_position(forecast.weather.index, 35.34, 25.13, forecast.time_offset)
    theirs = sum(FORECAST["hourly"]["global_tilted_irradiance"][1:])

    def total(**options):
        poa = pipeline.plane_of_array(forecast.weather, sun, tilt=30, azimuth=180, **options)
        return poa["poa_global"].sum()

    assert total(sky_model="isotropic") == pytest.approx(theirs, rel=0.005)
    # Perez, our default, adds the brighter sky around the sun: 9 % in this December week.
    assert 1.05 < total() / theirs < 1.12
