import dataclasses
import json
from pathlib import Path

import pytest

from app.model.optimize import optimize, orientation_yields
from app.model.simulate import annual_yield, simulate
from app.model.system import PVSystem
from app.sources.pvgis import parse_tmy

FIXTURES = Path(__file__).parent / "fixtures"
SYSTEM = PVSystem(latitude=35.34, longitude=25.13, tilt=30, azimuth=180, kwp=5)


@pytest.fixture(scope="module")
def year():
    return parse_tmy(json.loads((FIXTURES / "pvgis_tmy_heraklion.json").read_text()))


@pytest.fixture(scope="module")
def result(year):
    return optimize(SYSTEM, year.weather, year.time_offset)


@pytest.mark.parametrize(("tilt", "azimuth"), [(30, 180), (10, 90), (60, 300)])
def test_batched_yields_equal_the_full_simulation(year, tilt, azimuth):
    system = dataclasses.replace(SYSTEM, tilt=tilt, azimuth=azimuth)
    full = annual_yield(simulate(system, year.weather, year.time_offset)["ac_kw"], system.kwp)

    batched = orientation_yields(SYSTEM, year.weather, year.time_offset, [(0, 0), (tilt, azimuth)])

    assert batched[1] == pytest.approx(full.specific_yield)


def test_best_roof_in_heraklion_faces_south_at_a_moderate_tilt(result):
    assert 25 <= result.best_tilt <= 35
    assert 165 <= result.best_azimuth <= 195


def test_grid_covers_every_direction_and_tilt(result):
    assert result.tilts[0] == 0 and result.tilts[-1] == 90
    assert result.azimuths[0] == 0 and result.azimuths[-1] == 345
    assert len(result.specific_yield) == len(result.tilts)
    assert all(len(row) == len(result.azimuths) for row in result.specific_yield)


def test_direction_makes_no_difference_to_a_flat_panel(result):
    assert len(set(result.specific_yield[0])) == 1


def test_best_is_at_least_as_good_as_every_grid_point(result):
    assert result.best_specific_yield >= max(max(row) for row in result.specific_yield)


def test_system_size_does_not_change_the_result_per_kwp(year, result):
    bigger = optimize(dataclasses.replace(SYSTEM, kwp=50), year.weather, year.time_offset)

    assert bigger.best_specific_yield == pytest.approx(result.best_specific_yield)
