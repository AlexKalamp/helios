import json
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.sources.cache import JsonCache
from app.sources.openmeteo import OpenMeteoClient

FIXTURES = Path(__file__).parent / "fixtures"
FORECAST = json.loads((FIXTURES / "openmeteo_forecast_heraklion.json").read_text())
SYSTEM = {"latitude": 35.34, "longitude": 25.13, "tilt": 30, "azimuth": 180, "kwp": 5}


@pytest.fixture
def make_api(tmp_path):
    def make(reply=None, now=datetime(2026, 12, 21, 5, tzinfo=UTC)):
        reply = reply or httpx.Response(200, json=FORECAST)
        client = OpenMeteoClient(
            cache=JsonCache(tmp_path, max_age_s=3600),
            http=httpx.Client(transport=httpx.MockTransport(lambda request: reply)),
            sleep=lambda seconds: None,
            now=lambda: now,
        )
        return TestClient(create_app(open_meteo=client, now=lambda: now))

    return make


def forecast(api, **system):
    return api.post("/api/forecast", json={"system": {**SYSTEM, **system}})


def test_forecast_covers_seven_local_days(make_api):
    body = forecast(make_api()).json()

    assert body["timezone"] == "Europe/Athens"
    assert len(body["hours"]) == 168
    assert datetime.fromisoformat(body["hours"][0]["time"]) == datetime(
        2026, 12, 20, 22, tzinfo=UTC
    )
    assert [day["date"] for day in body["days"]] == [f"2026-12-{d}" for d in range(21, 28)]


def test_hours_add_up_to_the_daily_energy(make_api):
    body = forecast(make_api()).json()

    total = sum(hour["power_kw"] for hour in body["hours"])
    assert sum(day["energy_kwh"] for day in body["days"]) == pytest.approx(total)
    assert 5 < body["days"][0]["energy_kwh"] < 30


def test_every_day_has_a_likely_range(make_api):
    days = forecast(make_api()).json()["days"]

    for day in days:
        assert 0 <= day["low_kwh"] < day["energy_kwh"] < day["high_kwh"]


def test_cloudier_days_get_a_wider_range(make_api):
    api = make_api()
    dark = json.loads(json.dumps(FORECAST))
    for name in ("shortwave_radiation", "direct_normal_irradiance", "diffuse_radiation"):
        dark["hourly"][name] = [0.3 * value for value in dark["hourly"][name]]

    sunny = forecast(api).json()["days"][1]
    cloudy = forecast(make_api(httpx.Response(200, json=dark)), latitude=35.4).json()["days"][1]

    def width(day):
        return (day["high_kwh"] - day["low_kwh"]) / day["energy_kwh"]

    assert width(cloudy) > 2 * width(sunny)


def test_hours_carry_the_weather(make_api):
    hour = forecast(make_api()).json()["hours"][12]

    assert 0 <= hour["cloud_cover"] <= 1
    assert 5 < hour["temp_air"] < 30


def test_best_hours_on_a_sunny_day_are_around_midday(make_api):
    best = forecast(make_api()).json()["days"][1]["best_hours"]

    start = datetime.fromisoformat(best["start"])
    assert 7 <= start.astimezone(UTC).hour <= 10  # 09:00 to 12:00 in Athens
    assert (datetime.fromisoformat(best["end"]) - start).total_seconds() == 3 * 3600


def test_no_best_hours_left_in_the_evening(make_api):
    body = forecast(make_api(now=datetime(2026, 12, 21, 18, tzinfo=UTC))).json()

    assert body["days"][0]["best_hours"] is None
    assert body["days"][0]["energy_kwh"] > 5
    assert body["days"][1]["best_hours"] is not None


def test_forecast_names_its_retrieval_time_and_assumptions(make_api):
    body = forecast(make_api(), system_loss=0.2).json()

    assert datetime.fromisoformat(body["retrieved_at"]) == datetime(2026, 12, 21, 5, tzinfo=UTC)
    assert {a["key"]: a["value"] for a in body["assumptions"]}["system_loss"] == 0.2


def test_forecast_uses_the_system_description(make_api):
    api = make_api()
    south = sum(day["energy_kwh"] for day in forecast(api).json()["days"])
    north = sum(day["energy_kwh"] for day in forecast(api, azimuth=0).json()["days"])
    double = sum(day["energy_kwh"] for day in forecast(api, kwp=10).json()["days"])

    assert north < 0.6 * south
    assert double == pytest.approx(2 * south)


def test_outage_is_a_503(make_api):
    response = forecast(make_api(reply=httpx.Response(503)))

    assert response.status_code == 503
    assert response.json()["code"] == "weather_unavailable"


def test_forecast_that_is_too_short_is_a_503(make_api):
    # The recording ends on 29 December, so on the 26th a week is no longer covered.
    response = forecast(make_api(now=datetime(2026, 12, 26, 5, tzinfo=UTC)))

    assert response.status_code == 503
