import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app

FIXTURES = Path(__file__).parent / "fixtures"
FORECAST = json.loads((FIXTURES / "openmeteo_forecast_heraklion.json").read_text())
SYSTEM = {"latitude": 35.34, "longitude": 25.13, "tilt": 30, "azimuth": 180, "kwp": 5}


RETRIEVED = "2026-12-21T05:00:00Z"


@pytest.fixture
def make_api():
    def make(now=datetime(2026, 12, 21, 5, tzinfo=UTC)):
        return TestClient(create_app(now=lambda: now))

    return make


def forecast(api, hourly=None, **system):
    return api.post(
        "/api/forecast",
        json={
            "system": {**SYSTEM, **system},
            "weather": {
                "retrieved_at": RETRIEVED,
                "timezone": FORECAST["timezone"],
                "hourly": hourly or FORECAST["hourly"],
            },
        },
    )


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
    dark = {**FORECAST["hourly"]}
    for name in ("shortwave_radiation", "direct_normal_irradiance", "diffuse_radiation"):
        dark[name] = [0.3 * value for value in dark[name]]

    sunny = forecast(api).json()["days"][1]
    cloudy = forecast(api, hourly=dark).json()["days"][1]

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


def test_incomplete_weather_is_a_503(make_api):
    gap = {**FORECAST["hourly"], "cloud_cover": [None] * len(FORECAST["hourly"]["time"])}
    response = forecast(make_api(), hourly=gap)

    assert response.status_code == 503
    assert response.json()["code"] == "weather_unavailable"


def test_an_endless_forecast_is_refused(make_api):
    endless = {**FORECAST["hourly"], "cloud_cover": [0] * 100_000}

    assert forecast(make_api(), hourly=endless).status_code == 422


def test_defaults_tell_the_browser_how_to_ask_for_the_weather(make_api):
    request = make_api().get("/api/defaults").json()["forecast_request"]

    assert request["url"] == "https://api.open-meteo.com/v1/forecast"
    assert request["params"]["forecast_days"] == 9
    assert request["coord_decimals"] == 2
    assert request["max_age_s"] == 3600


def test_forecast_that_is_too_short_is_a_503(make_api):
    # The recording ends on 29 December, so on the 26th a week is no longer covered.
    response = forecast(make_api(now=datetime(2026, 12, 26, 5, tzinfo=UTC)))

    assert response.status_code == 503


def test_forecast_adds_up_two_roof_sides(make_api):
    api = make_api()

    def total(**system):
        body = forecast(api, **system).json()
        return body["kwp"], sum(day["energy_kwh"] for day in body["days"])

    _, east = total(azimuth=90, kwp=3)
    _, west = total(azimuth=270, kwp=2)
    kwp, both = total(azimuth=90, kwp=3, second={"tilt": 30, "azimuth": 270, "kwp": 2})

    assert kwp == 5
    assert both == pytest.approx(east + west)
