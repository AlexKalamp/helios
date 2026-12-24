"""Get PVGIS data ready for the listed cities, so that they work instantly.

It ships with the code; only what is missing there is downloaded.

Runs while the Docker image is built: .venv/bin/python -m app.precache
"""

import sys

from app import bundle
from app.config import BUNDLED_DATA_DIR, CACHE_DIR, CITIES
from app.model.system import PVSystem
from app.sources.fetch import RequestRejectedError, SourceUnavailableError
from app.sources.pvgis import PvgisClient


def main(client: PvgisClient | None = None) -> int:
    if client is None:
        bundle.unpack(BUNDLED_DATA_DIR, CACHE_DIR)
        client = PvgisClient()
    for city in CITIES:
        # The roof the form starts with, so its cross-check is ready too.
        system = PVSystem(city.latitude, city.longitude, tilt=30, azimuth=180, kwp=1)
        try:
            client.tmy(city.latitude, city.longitude)
            client.pvcalc(system)
        except SourceUnavailableError as error:
            # Only a head start: the app fetches the data later if it is missing.
            print(f"{city.name}: skipped, {error}")
        except RequestRejectedError as error:
            print(f"{city.name}: check its coordinates, {error}")
            return 1
        else:
            print(f"{city.name}: ready")
    return 0


if __name__ == "__main__":
    sys.exit(main())
