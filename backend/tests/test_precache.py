import json
from pathlib import Path

import httpx

from app import bundle, precache
from app.config import BUNDLED_DATA_DIR, CITIES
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


def test_bundled_data_covers_every_city_without_the_network(tmp_path, capsys):
    bundle.unpack(BUNDLED_DATA_DIR, tmp_path)
    offline = make_client(tmp_path, lambda request: httpx.Response(503))

    assert precache.main(offline) == 0
    assert capsys.readouterr().out.count("ready") == len(CITIES)


def test_unpacking_keeps_newer_files(tmp_path):
    source, cache = tmp_path / "source", tmp_path / "cache"
    source.mkdir()
    (source / "tmy-1.json").write_text('"old"')
    (source / "tmy-2.json").write_text('"old"')
    bundle.pack(source, tmp_path / "packed")
    cache.mkdir()
    (cache / "tmy-1.json").write_text('"new"')

    bundle.unpack(tmp_path / "packed", cache)

    assert (cache / "tmy-1.json").read_text() == '"new"'
    assert (cache / "tmy-2.json").read_text() == '"old"'
