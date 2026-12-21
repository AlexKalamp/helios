"""Joins the data sources and the model to answer the Plan tab's questions."""

import logging
from dataclasses import asdict

from app.config import ASSUMPTIONS
from app.model.economics import CostInputs, payback
from app.model.optimize import optimize, orientation_yields
from app.model.simulate import annual_yield, simulate
from app.model.system import PVSystem
from app.schemas import (
    AssumptionOut,
    BestRoofOut,
    EconomicsOut,
    OptimizeResponse,
    PlanResponse,
    PvgisCheckOut,
    WeatherSourceOut,
    YourRoofOut,
)
from app.sources.fetch import SourceError
from app.sources.pvgis import PvgisClient

logger = logging.getLogger(__name__)


def make_plan(client: PvgisClient, system: PVSystem, costs: CostInputs) -> PlanResponse:
    year = client.tmy(system.latitude, system.longitude)
    result = annual_yield(simulate(system, year.weather, year.time_offset)["ac_kw"], system.kwp)
    return PlanResponse(
        kwp=system.kwp,
        annual_kwh=result.annual_kwh,
        monthly_kwh=result.monthly_kwh,
        specific_yield=result.specific_yield,
        economics=EconomicsOut(**asdict(payback(result.annual_kwh, system.kwp, costs))),
        pvgis=_pvgis_check(client, system, result.annual_kwh),
        weather_source=WeatherSourceOut(
            radiation_db=year.radiation_db, year_min=year.year_min, year_max=year.year_max
        ),
        assumptions=_assumptions(system),
    )


def compare_orientations(client: PvgisClient, system: PVSystem) -> OptimizeResponse:
    year = client.tmy(system.latitude, system.longitude)
    roofs = optimize(system, year.weather, year.time_offset)
    (yours,) = orientation_yields(
        system, year.weather, year.time_offset, [(system.tilt, system.azimuth)]
    )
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


def _pvgis_check(client: PvgisClient, system: PVSystem, annual_kwh: float) -> PvgisCheckOut | None:
    """PVGIS's own estimate. Only a cross-check, so the plan goes ahead without it."""
    try:
        theirs = client.pvcalc(system)
    except SourceError as error:
        logger.warning("No PVGIS cross-check: %s", error)
        return None
    return PvgisCheckOut(
        annual_kwh=theirs.annual_kwh,
        monthly_kwh=theirs.monthly_kwh,
        year_to_year_sd_kwh=theirs.annual_sd_kwh,
        difference=annual_kwh / theirs.annual_kwh - 1,
    )


def _assumptions(system: PVSystem) -> list[AssumptionOut]:
    used = {
        "system_loss": system.system_loss,
        "temp_coeff": system.temp_coeff,
    }
    result = []
    for key, item in ASSUMPTIONS.items():
        value = used.get(key, item.value)
        source = item.source if value == item.value else "Your input"
        result.append(
            AssumptionOut(key=key, label=item.label, value=value, unit=item.unit, source=source)
        )
    return result
