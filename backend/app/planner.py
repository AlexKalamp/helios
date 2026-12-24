"""Joins the data sources and the model to answer the Plan tab's questions."""

import logging
from dataclasses import asdict

import pandas as pd

from app.assumptions import assumptions_for
from app.config import BATTERY_SIZES_KWH, default
from app.model.battery import EnergyUse, use_energy
from app.model.economics import CostInputs, payback
from app.model.household import household_load
from app.model.optimize import orientation_yields
from app.model.simulate import annual_yield, total_power
from app.model.system import PVSystem
from app.roofs import RoofScanner
from app.schemas import (
    BatteryOut,
    BestRoofOut,
    CostsIn,
    EconomicsOut,
    HouseholdOut,
    OptimizeResponse,
    PlanResponse,
    PvgisCheckOut,
    WeatherSourceOut,
    YourRoofOut,
)
from app.sources.fetch import SourceError
from app.sources.household import load_profile
from app.sources.pvgis import PvgisClient

logger = logging.getLogger(__name__)


def make_plan(client: PvgisClient, sides: list[PVSystem], costs: CostsIn) -> PlanResponse:
    system = sides[0]  # place and losses are the same for all
    kwp = sum(side.kwp for side in sides)
    year = client.tmy(system.latitude, system.longitude)
    ac_kw = total_power(sides, year.weather, year.time_offset)
    result = annual_yield(ac_kw, kwp)
    household, batteries = _own_use(system, ac_kw, costs)
    prices = CostInputs(
        cost_per_kwp=costs.cost_per_kwp,
        price_per_kwh=costs.price_per_kwh,
        self_consumption=household.used_share,
        export_price_per_kwh=costs.export_price_per_kwh,
    )
    return PlanResponse(
        kwp=kwp,
        annual_kwh=result.annual_kwh,
        monthly_kwh=result.monthly_kwh,
        specific_yield=result.specific_yield,
        economics=EconomicsOut(**asdict(payback(result.annual_kwh, kwp, prices))),
        household=household,
        batteries=batteries,
        pvgis=_pvgis_check(client, sides, result.annual_kwh),
        weather_source=WeatherSourceOut(
            radiation_db=year.radiation_db, year_min=year.year_min, year_max=year.year_max
        ),
        assumptions=assumptions_for(system, with_battery=True),
    )


def _own_use(
    system: PVSystem, ac_kw: pd.Series, costs: CostsIn
) -> tuple[HouseholdOut, list[BatteryOut]]:
    """How much of the output the home uses itself, and what batteries would change."""
    output = ac_kw.to_numpy()
    load = household_load(
        ac_kw.index, system.latitude, system.longitude, load_profile(), costs.annual_use_kwh
    )

    def use(capacity_kwh: float) -> EnergyUse:
        power_kw = capacity_kwh / default("battery_hours")
        return use_energy(output, load, capacity_kwh, default("battery_efficiency"), power_kw)

    def shares(result: EnergyUse) -> dict[str, float]:
        used = result.used_directly + result.from_battery
        return {
            "used_share": used / output.sum() if output.sum() > 0 else 0.0,
            "covered_share": used / load.sum() if load.sum() > 0 else 0.0,
        }

    without = use(0)
    batteries = []
    for size in sorted({*BATTERY_SIZES_KWH, costs.battery_kwh} - {0}):
        result = use(size)
        extra = (
            result.from_battery * costs.price_per_kwh
            - (without.exported - result.exported) * costs.export_price_per_kwh
        )
        cost = size * costs.battery_cost_per_kwh
        batteries.append(
            BatteryOut(
                capacity_kwh=size,
                cost=cost,
                extra_savings=extra,
                payback_years=cost / extra if extra > 0 else None,
                **shares(result),
            )
        )
    return HouseholdOut(**shares(without)), batteries


def compare_orientations(
    client: PvgisClient, scanner: RoofScanner, sides: list[PVSystem]
) -> OptimizeResponse:
    system = sides[0]
    year = client.tmy(system.latitude, system.longitude)
    roofs = scanner.scan(system, year)
    yields = orientation_yields(
        system, year.weather, year.time_offset, [(side.tilt, side.azimuth) for side in sides]
    )
    # Both sides together, per kWp.
    produced = sum(side.kwp * y for side, y in zip(sides, yields, strict=True))
    yours = produced / sum(side.kwp for side in sides)
    return OptimizeResponse(
        tilts=list(roofs.tilts),
        azimuths=list(roofs.azimuths),
        specific_yield=roofs.specific_yield,
        best=BestRoofOut(
            tilt=roofs.best_tilt,
            azimuth=roofs.best_azimuth,
            specific_yield=roofs.best_specific_yield,
        ),
        yours=YourRoofOut(
            specific_yield=yours,
            # The best is searched in 2° and 5° steps, so an in-between roof can edge past it.
            share_of_best=min(yours / roofs.best_specific_yield, 1.0),
        ),
    )


def _pvgis_check(
    client: PvgisClient, sides: list[PVSystem], annual_kwh: float
) -> PvgisCheckOut | None:
    """PVGIS's own estimate. Only a cross-check, so the plan goes ahead without it."""
    try:
        theirs = [client.pvcalc(side) for side in sides]
    except SourceError as error:
        logger.warning("No PVGIS cross-check: %s", error)
        return None
    total = sum(side.annual_kwh for side in theirs)
    return PvgisCheckOut(
        annual_kwh=total,
        monthly_kwh=[sum(month) for month in zip(*(s.monthly_kwh for s in theirs), strict=True)],
        # A sunny year is sunny for both sides, so their variations add up.
        year_to_year_sd_kwh=sum(side.annual_sd_kwh for side in theirs),
        difference=annual_kwh / total - 1,
    )
