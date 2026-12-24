import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.sources.cache import JsonCache
from app.sources.pvgis import PvgisClient

FIXTURES = Path(__file__).parent / "fixtures"
TMY = json.loads((FIXTURES / "pvgis_tmy_heraklion.json").read_text())
PVCALC = json.loads((FIXTURES / "pvgis_pvcalc_heraklion.json").read_text())
SEA = {"message": "Location over the sea. Please, select another location"}

SYSTEM = {"latitude": 35.34, "longitude": 25.13, "tilt": 30, "azimuth": 180, "kwp": 5}
COSTS = {
    "cost_per_kwp": 1000,
    "price_per_kwh": 0.2,
    "export_price_per_kwh": 0.05,
    "annual_use_kwh": 4000,
    "battery_kwh": 7,
    "battery_cost_per_kwh": 400,
}


class FakePvgis:
    def __init__(self):
        self.tmy = httpx.Response(200, json=TMY)
        self.pvcalc = httpx.Response(200, json=PVCALC)
        self.calls = []

    def __call__(self, request):
        tool = "pvcalc" if request.url.path.endswith("PVcalc") else "tmy"
        self.calls.append(tool)
        return getattr(self, tool)


@pytest.fixture
def pvgis():
    return FakePvgis()


@pytest.fixture
def api(pvgis, tmp_path):
    client = PvgisClient(
        cache=JsonCache(tmp_path, max_age_s=3600),
        http=httpx.Client(transport=httpx.MockTransport(pvgis)),
        sleep=lambda seconds: None,
    )
    return TestClient(create_app(client))


def plan(api, system=None, costs=None):
    return api.post(
        "/api/plan", json={"system": {**SYSTEM, **(system or {})}, "costs": costs or COSTS}
    )


def test_health(api):
    assert api.get("/api/health").json() == {"status": "ok"}


def test_defaults_come_from_the_config_module(api):
    body = api.get("/api/defaults").json()

    assert body["system_loss"] == 0.14
    assert body["temp_coeff"] == -0.004
    assert body["kwp_per_m2"] == 0.2
    assert body["roof_coverage"] == 0.35
    assert set(body["example_costs"]) == set(COSTS)
    assert body["cities"][0] == {"name": "Heraklion", "latitude": 35.34, "longitude": 25.13}


def test_plan_returns_yield_economics_and_pvgis_check(api):
    body = plan(api).json()

    assert body["kwp"] == 5
    assert body["annual_kwh"] == pytest.approx(7769, abs=1)
    assert body["specific_yield"] == pytest.approx(1554, abs=1)
    assert sum(body["monthly_kwh"]) == pytest.approx(body["annual_kwh"])
    assert body["economics"]["installed_cost"] == 5000
    used = body["household"]["used_share"]
    savings = 7768.8 * (used * 0.2 + (1 - used) * 0.05)
    assert body["economics"]["payback_years"] == pytest.approx(5000 / savings, rel=1e-3)
    assert body["pvgis"]["annual_kwh"] == pytest.approx(7608, abs=1)
    assert body["pvgis"]["difference"] == pytest.approx(0.021, abs=0.001)
    assert body["pvgis"]["year_to_year_sd_kwh"] == pytest.approx(152, abs=1)
    assert body["weather_source"] == {
        "radiation_db": "PVGIS-SARAH3",
        "year_min": 2005,
        "year_max": 2023,
    }


def test_plan_works_out_how_much_is_used_at_home(api):
    body = plan(api).json()
    household = body["household"]

    # Same energy, seen from the output and from the home's use.
    assert household["used_share"] * body["annual_kwh"] == pytest.approx(
        household["covered_share"] * 4000
    )
    # Homes with twice as much solar as they use measured 0.13 to 0.29 (study_household.py).
    assert 0.13 < household["used_share"] < 0.29


def test_plan_compares_batteries_including_the_one_asked_for(api):
    body = plan(api).json()
    batteries = body["batteries"]

    assert [battery["capacity_kwh"] for battery in batteries] == [2.5, 5, 7, 10, 15]
    covered = [body["household"]["covered_share"], *(b["covered_share"] for b in batteries)]
    assert covered == sorted(covered)
    assert covered[-1] <= 1
    chosen = batteries[2]
    assert chosen["cost"] == 2800
    assert chosen["payback_years"] == pytest.approx(2800 / chosen["extra_savings"])


def test_a_battery_does_not_pay_when_selling_is_worth_more(api):
    prices = {**COSTS, "price_per_kwh": 0.05, "export_price_per_kwh": 0.2}
    batteries = plan(api, costs=prices).json()["batteries"]

    assert all(b["extra_savings"] < 0 and b["payback_years"] is None for b in batteries)


def test_an_empty_house_without_a_battery_sells_everything(api):
    body = plan(api, costs={**COSTS, "annual_use_kwh": 0, "battery_kwh": 0}).json()

    assert body["household"] == {"used_share": 0, "covered_share": 0}
    assert [battery["capacity_kwh"] for battery in body["batteries"]] == [2.5, 5, 10, 15]


def test_plan_still_answers_when_only_the_pvgis_check_fails(api, pvgis):
    pvgis.pvcalc = httpx.Response(529)

    response = plan(api)

    assert response.status_code == 200
    assert response.json()["pvgis"] is None
    assert response.json()["annual_kwh"] > 7000


def test_plan_accepts_panel_area_instead_of_kwp(api):
    response = plan(api, {"kwp": None, "panel_area_m2": 25})

    assert response.json()["kwp"] == pytest.approx(5)


@pytest.mark.parametrize("size", [{"kwp": None}, {"kwp": 5, "panel_area_m2": 25}])
def test_plan_needs_exactly_one_way_of_giving_the_size(api, size):
    assert plan(api, size).status_code == 422


@pytest.mark.parametrize(
    "bad", [{"tilt": 91}, {"azimuth": -1}, {"latitude": 95}, {"kwp": 0}, {"system_loss": 14}]
)
def test_plan_rejects_impossible_systems(api, bad):
    assert plan(api, bad).status_code == 422


def test_assumptions_show_the_values_that_were_used(api):
    items = {a["key"]: a for a in plan(api, {"system_loss": 0.2}).json()["assumptions"]}

    assert items["system_loss"]["value"] == 0.2
    assert items["system_loss"]["source"] == "Your input"
    assert items["temp_coeff"]["value"] == -0.004
    assert items["temp_coeff"]["source"] != "Your input"


def test_optimize_reports_the_best_roof_and_how_yours_compares(api):
    body = api.post("/api/optimize", json={"system": {**SYSTEM, "azimuth": 90}}).json()

    assert body["best"]["tilt"] == 30
    assert body["best"]["azimuth"] == 180
    assert body["yours"]["share_of_best"] == pytest.approx(6542 / 7769, abs=0.001)
    assert len(body["specific_yield"]) == len(body["tilts"]) == 10


def test_your_roof_never_scores_above_the_best(api):
    # Between the tested angles, the exact optimum can beat the grid by a hair.
    body = api.post("/api/optimize", json={"system": {**SYSTEM, "tilt": 30.7}}).json()

    assert body["yours"]["share_of_best"] <= 1


def test_sea_location_gets_a_clear_error(api, pvgis):
    pvgis.tmy = httpx.Response(400, json=SEA)

    response = plan(api)

    assert response.status_code == 422
    assert response.json()["code"] == "no_data_here"


def test_pvgis_outage_is_a_503(api, pvgis):
    pvgis.tmy = httpx.Response(529)

    response = plan(api)

    assert response.status_code == 503
    assert response.json()["code"] == "weather_unavailable"


def test_plan_and_optimize_share_one_weather_download(api, pvgis):
    plan(api)
    api.post("/api/optimize", json={"system": SYSTEM})

    assert pvgis.calls.count("tmy") == 1


def test_serves_the_built_frontend(tmp_path):
    (tmp_path / "index.html").write_text("<title>Helios</title>")

    response = TestClient(create_app(frontend_dir=tmp_path)).get("/")

    assert "Helios" in response.text


def test_a_value_that_is_not_a_number_is_rejected_not_a_crash(api):
    body = '{"system": {"latitude": NaN, "longitude": 25, "tilt": 30, "azimuth": 180, "kwp": 5}}'

    response = api.post("/api/plan", content=body, headers={"Content-Type": "application/json"})

    assert response.status_code == 422
    assert response.json()["code"] == "invalid_input"


EAST = {"tilt": 20, "azimuth": 90, "kwp": 3}
WEST = {"tilt": 35, "azimuth": 270, "kwp": 2}


def test_two_roof_sides_make_what_each_makes_on_its_own(api):
    both = plan(api, {**EAST, "second": WEST}).json()
    east = plan(api, EAST).json()
    west = plan(api, WEST).json()

    assert both["kwp"] == 5
    assert both["annual_kwh"] == pytest.approx(east["annual_kwh"] + west["annual_kwh"])
    assert both["specific_yield"] == pytest.approx(both["annual_kwh"] / 5)
    assert both["economics"]["installed_cost"] == 5000


def test_splitting_a_side_in_two_changes_nothing(api):
    half = {"tilt": 30, "azimuth": 180, "kwp": 2.5}
    whole, halves = plan(api).json(), plan(api, {**half, "second": half}).json()

    assert halves["annual_kwh"] == pytest.approx(whole["annual_kwh"])
    assert halves["household"]["used_share"] == pytest.approx(whole["household"]["used_share"])


def test_the_pvgis_check_covers_both_sides(api):
    one, two = plan(api).json()["pvgis"], plan(api, {"second": WEST}).json()["pvgis"]

    # The fake PVGIS gives every side the same yield per kWp, here for 5 and for 5 + 2 kWp.
    assert two["annual_kwh"] == pytest.approx(7 / 5 * one["annual_kwh"])
    assert two["monthly_kwh"] == pytest.approx([7 / 5 * month for month in one["monthly_kwh"]])
    assert two["year_to_year_sd_kwh"] == pytest.approx(7 / 5 * one["year_to_year_sd_kwh"])


def test_optimize_weighs_the_sides_by_their_size(api):
    def yours(system):
        body = api.post("/api/optimize", json={"system": {**SYSTEM, **system}}).json()
        return body["yours"]["specific_yield"]

    both = yours({**EAST, "second": WEST})

    assert both == pytest.approx((3 * yours(EAST) + 2 * yours(WEST)) / 5)


@pytest.mark.parametrize(
    "second",
    [
        {"tilt": 30, "azimuth": 90},
        {**EAST, "panel_area_m2": 10},
        {**EAST, "tilt": 95},
        {**EAST, "azimuth": None},
    ],
)
def test_the_second_side_is_checked_like_the_first(api, second):
    assert plan(api, {"second": second}).status_code == 422
