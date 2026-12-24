import dataclasses
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from app.model.optimize import optimize
from app.model.system import PVSystem
from app.roofs import RoofScanner
from app.sources.pvgis import parse_tmy

FIXTURES = Path(__file__).parent / "fixtures"
SYSTEM = PVSystem(latitude=35.34, longitude=25.13, tilt=30, azimuth=180, kwp=5)


@pytest.fixture(scope="module")
def year():
    return parse_tmy(json.loads((FIXTURES / "pvgis_tmy_heraklion.json").read_text()))


class CountingScan:
    """Runs instead of the real scan and records how many run at the same moment."""

    def __init__(self):
        self.calls = 0
        self.running = 0
        self.most_at_once = 0
        self._lock = threading.Lock()

    def __call__(self, system, weather, time_offset):
        with self._lock:
            self.calls += 1
            self.running += 1
            self.most_at_once = max(self.most_at_once, self.running)
        time.sleep(0.02)
        with self._lock:
            self.running -= 1
        return object()


def test_scans_with_the_real_optimiser_by_default(year):
    result = RoofScanner().scan(SYSTEM, year)

    assert result == optimize(SYSTEM, year.weather, year.time_offset)


def test_a_different_roof_at_the_same_place_reuses_the_scan(year):
    scan = CountingScan()
    scanner = RoofScanner(scan)

    first = scanner.scan(SYSTEM, year)
    second = scanner.scan(dataclasses.replace(SYSTEM, tilt=10, azimuth=90, kwp=9), year)

    assert scan.calls == 1
    assert first is second


@pytest.mark.parametrize("change", [{"latitude": 37.98}, {"system_loss": 0.2}, {"temp_coeff": 0}])
def test_anything_that_changes_the_yield_needs_a_new_scan(year, change):
    scan = CountingScan()
    scanner = RoofScanner(scan)

    scanner.scan(SYSTEM, year)
    scanner.scan(dataclasses.replace(SYSTEM, **change), year)

    assert scan.calls == 2


def test_only_one_scan_runs_at_a_time(year):
    # Each needs a lot of memory; several at once would not fit on a small server.
    scan = CountingScan()
    scanner = RoofScanner(scan)
    systems = [dataclasses.replace(SYSTEM, system_loss=loss / 100) for loss in range(10, 18)]

    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda system: scanner.scan(system, year), systems))

    assert scan.calls == 8
    assert scan.most_at_once == 1


def test_old_scans_are_forgotten(year):
    scan = CountingScan()
    scanner = RoofScanner(scan, max_kept=2)
    systems = [dataclasses.replace(SYSTEM, system_loss=loss) for loss in (0.1, 0.2, 0.3)]

    for system in [*systems, systems[0]]:
        scanner.scan(system, year)

    assert scan.calls == 4
