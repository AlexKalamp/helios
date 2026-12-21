"""Record real PVGIS responses for the tests. Run by hand; tests never touch the network.

Usage (from backend/): python scripts/record_fixtures.py
"""

import json
from pathlib import Path

import httpx

BASE_URL = "https://re.jrc.ec.europa.eu/api/v5_3"
FIXTURES = Path(__file__).parent.parent / "tests" / "fixtures"
HERAKLION = {"lat": 35.34, "lon": 25.13, "outputformat": "json"}

REQUESTS = {
    "pvgis_tmy_heraklion.json": ("tmy", HERAKLION),
    # 17.44 % = our 14 % system loss combined with a 96 % efficient inverter.
    "pvgis_pvcalc_heraklion.json": (
        "PVcalc",
        {**HERAKLION, "peakpower": 1, "loss": 17.44, "angle": 30, "aspect": 0},
    ),
}


def main() -> None:
    FIXTURES.mkdir(parents=True, exist_ok=True)
    for filename, (tool, params) in REQUESTS.items():
        response = httpx.get(f"{BASE_URL}/{tool}", params=params, timeout=60)
        response.raise_for_status()
        path = FIXTURES / filename
        path.write_text(json.dumps(response.json(), separators=(",", ":")) + "\n")
        print(f"{path.name}: {path.stat().st_size / 1024:.0f} kB")


if __name__ == "__main__":
    main()
