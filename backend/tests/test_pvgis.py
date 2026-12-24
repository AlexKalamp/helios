import json
from pathlib import Path

import httpx
import pandas as pd
import pytest

from app.model.simulate import annual_yield, simulate
from app.model.system import PVSystem
from app.sources.cache import JsonCache
from app.sources.fetch import NoDataHereError, RequestRejectedError, SourceUnavailableError
from app.sources.pvgis import PvgisClient

FIXTURES = Path(__file__).parent / "fixtures"
TMY = json.loads((FIXTURES / "pvgis_tmy_heraklion.json").read_text())
PVCALC = json.loads((FIXTURES / "pvgis_pvcalc_heraklion.json").read_text())
SEA = {"message": "Location over the sea. Please, select another location", "status": 400}
SYSTEM = PVSystem(latitude=35.34, longitude=25.13, tilt=30, azimuth=180, kwp=5)


class FakePvgis:
    """Stands in for the PVGIS server: replays responses in order and records requests."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.requests = []

    def __call__(self, request):
        self.requests.append(request)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


@pytest.fixture
def make_client(tmp_path):
    def make(*replies):
        server = FakePvgis(*replies)
        client = PvgisClient(
            cache=JsonCache(tmp_path, max_age_s=3600),
            http=httpx.Client(transport=httpx.MockTransport(server)),
            sleep=lambda seconds: None,
        )
        return client, server

    return make


def test_tmy_is_parsed_into_model_weather(make_client):
    client, _ = make_client(httpx.Response(200, json=TMY))

    tmy = client.tmy(35.34, 25.13)

    assert list(tmy.weather.columns) == ["ghi", "dni", "dhi", "temp_air", "wind_speed"]
    assert len(tmy.weather) == 8760
    row = tmy.weather.loc["2013-01-01 07:00+00:00"]
    assert row.to_dict() == {
        "ghi": 152.0,
        "dni": 106.01,
        "dhi": 123.0,
        "temp_air": 9.99,
        "wind_speed": 1.74,
    }
    assert tmy.time_offset == pd.Timedelta(hours=0.1627)
    assert tmy.radiation_db == "PVGIS-SARAH3"
    assert (tmy.year_min, tmy.year_max) == (2005, 2023)


def test_requests_go_to_the_pinned_version_with_rounded_coordinates(make_client):
    client, server = make_client(httpx.Response(200, json=TMY))

    client.tmy(35.341234, 25.129876)

    url = server.requests[0].url
    assert url.path == "/api/v5_3/tmy"
    assert (url.params["lat"], url.params["lon"]) == ("35.34", "25.13")


def test_second_nearby_request_is_served_from_the_cache(make_client):
    client, server = make_client(httpx.Response(200, json=TMY))

    first = client.tmy(35.341, 25.131)
    second = client.tmy(35.339, 25.129)

    assert len(server.requests) == 1
    pd.testing.assert_frame_equal(first.weather, second.weather)


def test_pvcalc_result_is_scaled_to_the_system_size(make_client):
    client, _ = make_client(httpx.Response(200, json=PVCALC))

    result = client.pvcalc(SYSTEM)

    assert result.annual_kwh == pytest.approx(5 * 1521.68)
    assert result.annual_sd_kwh == pytest.approx(5 * 30.31)
    assert len(result.monthly_kwh) == 12
    assert result.monthly_kwh[0] == pytest.approx(5 * 83.5)


@pytest.mark.parametrize(("azimuth", "aspect"), [(180, 0), (90, -90), (270, 90), (0, -180)])
def test_pvcalc_converts_azimuth_to_the_pvgis_convention(make_client, azimuth, aspect):
    client, server = make_client(httpx.Response(200, json=PVCALC))

    client.pvcalc(PVSystem(latitude=35.34, longitude=25.13, tilt=30, azimuth=azimuth, kwp=5))

    assert float(server.requests[0].url.params["aspect"]) == aspect


def test_pvcalc_sends_system_and_inverter_losses_as_one_percentage(make_client):
    client, server = make_client(httpx.Response(200, json=PVCALC))

    client.pvcalc(SYSTEM)

    assert float(server.requests[0].url.params["loss"]) == pytest.approx(17.44)


def test_sea_location_is_reported_and_not_retried(make_client):
    client, server = make_client(httpx.Response(400, json=SEA))

    with pytest.raises(NoDataHereError, match="over the sea"):
        client.tmy(34, 20)
    assert len(server.requests) == 1


def test_other_bad_requests_keep_the_pvgis_message(make_client):
    client, _ = make_client(httpx.Response(400, json={"message": "angle: Incorrect value."}))

    with pytest.raises(RequestRejectedError, match="Incorrect value"):
        client.pvcalc(SYSTEM)


@pytest.mark.parametrize(
    "failure",
    [httpx.Response(429), httpx.Response(529), httpx.Response(503), httpx.ReadTimeout("slow")],
)
def test_temporary_failures_are_retried(make_client, failure):
    client, server = make_client(failure, httpx.Response(200, json=TMY))

    assert len(client.tmy(35.34, 25.13).weather) == 8760
    assert len(server.requests) == 2


def test_gives_up_after_three_attempts(make_client):
    client, server = make_client(*[httpx.Response(529)] * 3)

    with pytest.raises(SourceUnavailableError):
        client.tmy(35.34, 25.13)
    assert len(server.requests) == 3


def test_maintenance_redirect_counts_as_an_outage(make_client):
    # During maintenance PVGIS sends every request to a notice page.
    moved = httpx.Response(302, headers={"location": "https://example.org/unavailable"})
    client, _ = make_client(*[moved] * 3)

    with pytest.raises(SourceUnavailableError):
        client.tmy(35.34, 25.13)


def test_whole_and_decimal_angles_share_a_cache_entry(make_client):
    # The web form sends 30.0 where our own code says 30.
    client, server = make_client(httpx.Response(200, json=PVCALC))

    client.pvcalc(PVSystem(35.34, 25.13, tilt=30, azimuth=180, kwp=1))
    client.pvcalc(PVSystem(35.34, 25.13, tilt=30.0, azimuth=180.0, kwp=1))
    assert len(server.requests) == 1


def test_failures_are_not_cached(make_client):
    client, server = make_client(httpx.Response(400, json=SEA), httpx.Response(200, json=TMY))

    with pytest.raises(NoDataHereError):
        client.tmy(35.34, 25.13)

    assert len(client.tmy(35.34, 25.13).weather) == 8760


def test_unexpected_response_shape_is_reported_and_not_cached(make_client):
    client, _ = make_client(
        httpx.Response(200, text="<html>maintenance</html>"), httpx.Response(200, json=TMY)
    )

    with pytest.raises(SourceUnavailableError):
        client.tmy(35.34, 25.13)

    assert len(client.tmy(35.34, 25.13).weather) == 8760


def test_model_agrees_with_pvgis_for_heraklion(make_client):
    client, _ = make_client(httpx.Response(200, json=TMY), httpx.Response(200, json=PVCALC))

    tmy = client.tmy(SYSTEM.latitude, SYSTEM.longitude)
    ours = annual_yield(simulate(SYSTEM, tmy.weather, tmy.time_offset)["ac_kw"], SYSTEM.kwp)
    theirs = client.pvcalc(SYSTEM)

    assert ours.annual_kwh == pytest.approx(theirs.annual_kwh, rel=0.05)
