import json
from pathlib import Path

import httpx

from app import precache
from app.config import CITIES
from app.sources.cache import JsonCache
from app.sources.pvgis import PvgisClient

FIXTURES = Path(__file__).parent / "fixtures"
SEA = {"message": "Location over the sea. Please, select another location"}


def make_client(tmp_path, handler):
    http = httpx.Client(transport=httpx.MockTransport(handler))
    return PvgisClient(cache=JsonCache(tmp_path, 3600), http=http, sleep=lambda seconds: None)


def replay(request):
    tool = "pvcalc" if request.url.path.endswith("PVcalc") else "tmy"
    return httpx.Response(200, text=(FIXTURES / f"pvgis_{tool}_heraklion.json").read_text())


def test_stores_weather_and_cross_check_for_every_city(tmp_path):
    assert precache.main(make_client(tmp_path, replay)) == 0

    assert len(list(tmp_path.glob("tmy-*.json"))) == len(CITIES)
    assert len(list(tmp_path.glob("PVcalc-*.json"))) == len(CITIES)


def test_an_outage_does_not_break_the_image_build(tmp_path, capsys):
    down = make_client(tmp_path, lambda request: httpx.Response(503))

    assert precache.main(down) == 0
    assert "Heraklion: skipped" in capsys.readouterr().out


def test_a_city_in_the_sea_is_a_mistake_in_our_list(tmp_path):
    sea = make_client(tmp_path, lambda request: httpx.Response(400, text=json.dumps(SEA)))

    assert precache.main(sea) == 1


def test_city_coordinates_match_the_cache_rounding():
    # Otherwise picking the city would miss its cached weather.
    for city in CITIES:
        assert round(city.latitude, 2) == city.latitude
        assert round(city.longitude, 2) == city.longitude
