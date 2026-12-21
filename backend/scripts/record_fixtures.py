"""Record real PVGIS and Open-Meteo responses for the tests, which never use the network.

Run by hand.
Usage (from backend/): .venv/bin/python scripts/record_fixtures.py [file name ...]
"""

import json
import sys
from pathlib import Path

import httpx

PVGIS = "https://re.jrc.ec.europa.eu/api/v5_3"
FIXTURES = Path(__file__).parent.parent / "tests" / "fixtures"
HERAKLION = {"lat": 35.34, "lon": 25.13, "outputformat": "json"}

REQUESTS = {
    "pvgis_tmy_heraklion.json": (f"{PVGIS}/tmy", HERAKLION),
    # 17.44 % = our 14 % system loss combined with a 96 % efficient inverter.
    "pvgis_pvcalc_heraklion.json": (
        f"{PVGIS}/PVcalc",
        {**HERAKLION, "peakpower": 1, "loss": 17.44, "angle": 30, "aspect": 0},
    ),
    "openmeteo_forecast_heraklion.json": (
        "https://api.open-meteo.com/v1/forecast",
        {
            "latitude": 35.34,
            "longitude": 25.13,
            # The app does not ask for global_tilted_irradiance; it is here to check ours.
            "hourly": "shortwave_radiation,direct_normal_irradiance,diffuse_radiation,"
            "temperature_2m,wind_speed_10m,cloud_cover,global_tilted_irradiance",
            "tilt": 30,
            "azimuth": 0,
            "past_days": 1,
            "forecast_days": 9,
            "timezone": "auto",
            "timeformat": "unixtime",
            "wind_speed_unit": "ms",
        },
    ),
}


def main() -> None:
    only = sys.argv[1:]
    FIXTURES.mkdir(parents=True, exist_ok=True)
    for filename, (url, params) in REQUESTS.items():
        if only and filename not in only:
            continue
        response = httpx.get(url, params=params, timeout=60)
        response.raise_for_status()
        path = FIXTURES / filename
        path.write_text(json.dumps(response.json(), separators=(",", ":")) + "\n")
        print(f"{path.name}: {path.stat().st_size / 1024:.0f} kB")


if __name__ == "__main__":
    main()
