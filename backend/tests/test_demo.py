from pathlib import Path

import httpx
import pytest

from app import demo
from app.sources.cache import JsonCache
from app.sources.pvgis import PvgisClient

FIXTURES = Path(__file__).parent / "fixtures"


def client(tmp_path, handler):
    http = httpx.Client(transport=httpx.MockTransport(handler))
    return PvgisClient(cache=JsonCache(tmp_path, 3600), http=http, sleep=lambda seconds: None)


def replay(request):
    tool = "pvcalc" if request.url.path.endswith("PVcalc") else "tmy"
    return httpx.Response(200, text=(FIXTURES / f"pvgis_{tool}_heraklion.json").read_text())


def test_prints_our_yield_next_to_pvgis(tmp_path, capsys):
    exit_code = demo.main(["--kwp", "5"], client(tmp_path, replay))

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "Jan" in output and "Dec" in output
    assert "7,608" in output  # PVGIS: 5 x 1521.68 kWh
    assert "Assumptions" in output


def test_explains_a_sea_location_without_a_traceback(tmp_path, capsys):
    sea = httpx.Response(400, json={"message": "Location over the sea. Please, select another"})

    exit_code = demo.main(["--lat", "34", "--lon", "20"], client(tmp_path, lambda request: sea))

    assert exit_code == 1
    assert "over the sea" in capsys.readouterr().err


def test_invalid_input_is_explained(tmp_path, capsys):
    with pytest.raises(SystemExit):
        demo.main(["--tilt", "120"], client(tmp_path, replay))
    assert "tilt is out of range" in capsys.readouterr().err
