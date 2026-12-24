"""Study 1: Helios against PVGIS PVcalc, with the difference split by model step.

Works from the PVGIS answers kept in backend/data/pvgis, so it needs no network.
"""

import json
import math
import tempfile
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
import pvlib

from app import bundle
from app.config import BUNDLED_DATA_DIR, CITIES, City
from app.model import pipeline
from app.model.simulate import power
from app.model.system import PVSystem
from app.sources.cache import JsonCache
from app.sources.pvgis import PvgisClient, TypicalYear
from style import BLUE, GRID, INK, MUTED, NEUTRAL, ORANGE, WIDTH, save_figure, save_results

NAMES = {(city.latitude, city.longitude): city.name for city in CITIES}
SKY_MODELS = ("isotropic", "haydavies", "perez")
STEPS = {
    "irradiance": "Light on the panel",
    "reflection": "Reflection",
    "spectrum": "Light spectrum",
    "heat_low_light": "Heat and weak light",
    "inverter": "Inverter",
}


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        cache = Path(folder)
        bundle.unpack(BUNDLED_DATA_DIR, cache)
        client = PvgisClient(cache=JsonCache(cache, math.inf))
        runs = [
            compare(json.loads(path.read_text()), client) for path in cache.glob("PVcalc-*.json")
        ]
        gaps = gap_hours(client, CITIES[0])
    runs.sort(key=lambda run: (run["city"], run["tilt"], run["azimuth"]))
    south = [run for run in runs if run["tilt"] == 30 and run["azimuth"] == 180]
    heraklion = [run for run in runs if run["city"] == "Heraklion" and run["azimuth"] != 95]
    differences = [run["difference"] for run in runs]
    save_results(
        "pvcalc",
        {
            "runs": runs,
            "gap_hours": gaps,
            "count": len(runs),
            "cities": len(south),
            "south_mean": sum(run["difference"] for run in south) / len(south),
            "south_mean_heat_gap": sum(run["steps"]["heat_low_light"] for run in south)
            / len(south),
            "min": min(differences),
            "max": max(differences),
            "max_roof": max(run["difference"] for run in runs if run["tilt"] <= 30),
        },
    )
    draw_cities(south)
    draw_steps(heraklion)
    draw_months(next(run for run in south if run["city"] == "Heraklion"))


def gap_hours(client: PvgisClient, city: City) -> int:
    """Hours without any light although the sun is well up: gaps in the satellite record."""
    year = client.tmy(city.latitude, city.longitude)
    sun = pipeline.solar_position(
        year.weather.index, city.latitude, city.longitude, year.time_offset
    )
    return int(((year.weather["ghi"] == 0) & (sun["zenith"] < 80)).sum())


def compare(answer: dict, client: PvgisClient) -> dict:
    place = answer["inputs"]["location"]
    mounting = answer["inputs"]["mounting_system"]["fixed"]
    totals = answer["outputs"]["totals"]["fixed"]
    months = answer["outputs"]["monthly"]["fixed"]
    tilt = mounting["slope"]["value"]
    # PVGIS reports north as -179 degrees from south.
    azimuth = {1: 0}.get(mounting["azimuth"]["value"] + 180, mounting["azimuth"]["value"] + 180)
    system = PVSystem(place["latitude"], place["longitude"], tilt=tilt, azimuth=azimuth, kwp=1)
    if abs(answer["inputs"]["pv_module"]["system_loss"] - 100 * system.total_loss) > 0.01:
        raise ValueError("PVcalc was asked for other losses than ours")

    year = client.tmy(system.latitude, system.longitude)
    ours = helios(system, year)
    pvgis = {
        "irradiance": totals["H(i)_y"],
        "reflection": 1 + totals["l_aoi"] / 100,
        "spectrum": 1 + float(totals["l_spec"]) / 100,
        "heat_low_light": 1 + totals["l_tg"] / 100,
        "inverter": system.inverter_efficiency,
    }
    monthly = ours["hourly"].groupby(ours["hourly"].index.month)[["ac_kw", "poa_global"]].sum()
    energy = 100 * (monthly["ac_kw"].to_numpy() / [m["E_m"] for m in months] - 1)
    light = 100 * (monthly["poa_global"].to_numpy() / 1000 / [m["H(i)_m"] for m in months] - 1)
    return {
        "city": NAMES[(system.latitude, system.longitude)],
        "tilt": tilt,
        "azimuth": azimuth,
        "helios_kwh": ours["annual"],
        "pvgis_kwh": totals["E_y"],
        "difference": 100 * (ours["annual"] / totals["E_y"] - 1),
        "year_to_year_sd": 100 * totals["SD_y"] / totals["E_y"],
        "steps": {step: 100 * (ours[step] / pvgis[step] - 1) for step in STEPS},
        "heat_low_light_loss": {
            "helios": 100 * (ours["heat_low_light"] - 1),
            "pvgis": totals["l_tg"],
            **ours["huld"],
        },
        "sky_models": {
            name: 100 * (value / totals["H(i)_y"] - 1) for name, value in ours["sky"].items()
        },
        "monthly_energy": [float(value) for value in energy],
        "monthly_light": [float(value) for value in light],
        "monthly_sd": [100 * m["SD_m"] / m["E_m"] for m in months],
        "monthly_correlation": float(pd.Series(energy).corr(pd.Series(light))),
        "typical_year_source": [int(year.weather.index[year.weather.index.month == m].year[0])
                                for m in range(1, 13)],
    }  # fmt: skip


def helios(system: PVSystem, year: TypicalYear) -> dict:
    """Our result, and the factor each step contributes. Their product is the result."""
    weather = year.weather
    sun = pipeline.solar_position(
        weather.index, system.latitude, system.longitude, year.time_offset
    )
    hourly = power(system, weather, sun, system.tilt, system.azimuth)
    light = pipeline.plane_of_array(weather, sun, system.tilt, system.azimuth)
    effective = pipeline.effective_irradiance(light)
    dc = pipeline.dc_power(effective, hourly["cell_temp"], 1, system.temp_coeff)
    irradiance = light["poa_global"].sum() / 1000
    reached = effective.sum() / 1000
    return {
        "hourly": hourly,
        "annual": float(hourly["ac_kw"].sum()),
        "irradiance": irradiance,
        "reflection": reached / irradiance,
        "spectrum": 1.0,  # not modelled
        "heat_low_light": dc.sum() / reached,
        "inverter": hourly["ac_kw"].sum() / hourly["dc_kw"].sum(),
        # The panel model that PVGIS uses, fed with our light and cell temperature.
        "huld": {
            version: 100 * (_huld(effective, hourly["cell_temp"], version).sum() / reached - 1)
            for version in ("pvgis5", "pvgis6")
        },
        "sky": {
            model: float(
                pipeline.plane_of_array(weather, sun, system.tilt, system.azimuth, model)[
                    "poa_global"
                ].sum()
                / 1000
            )
            for model in SKY_MODELS
        },
    }


def _huld(effective: pd.Series, cell_temp: pd.Series, version: str) -> pd.Series:
    # The model takes a logarithm of the light and dips below zero when there is almost none.
    return pvlib.pvarray.huld(
        effective.clip(lower=1e-3), cell_temp, 1.0, cell_type="cSi", k_version=version
    ).clip(lower=0)


def draw_cities(runs: list[dict]) -> None:
    runs = sorted(runs, key=lambda run: run["difference"])
    figure, axes = plt.subplots(figsize=(WIDTH, 3.3))
    for row, run in enumerate(runs):
        spread = run["year_to_year_sd"]
        axes.plot([-spread, spread], [row, row], color=GRID, linewidth=7, solid_capstyle="butt")
        axes.plot(run["difference"], row, "o", color=BLUE, markersize=6)
        axes.annotate(
            f"{run['difference']:+.1f}", (run["difference"], row), xytext=(7, 0),
            textcoords="offset points", va="center", fontsize=7.5,
        )  # fmt: skip
    axes.axvline(0, color=MUTED, linewidth=0.8)
    axes.set_yticks(range(len(runs)), [run["city"] for run in runs])
    axes.grid(axis="y", visible=False)
    axes.set_xlabel("Helios minus PVcalc, % of annual energy (grey: one SD between years in PVGIS)")
    save_figure(figure, "pvcalc_cities")


def draw_steps(runs: list[dict]) -> None:
    figure, all_axes = plt.subplots(
        1, len(STEPS) + 1, figsize=(WIDTH, 2.4), sharey=True, sharex=True
    )
    labels = [_roof(run) for run in runs]
    columns = [("Total", lambda run: run["difference"])] + [
        (title, lambda run, step=step: run["steps"][step]) for step, title in STEPS.items()
    ]
    for axes, (title, value) in zip(all_axes, columns, strict=True):
        values = [value(run) for run in runs]
        color = INK if title == "Total" else BLUE
        axes.hlines(range(len(runs)), 0, values, color=color, linewidth=2)
        axes.plot(values, range(len(runs)), "o", color=color, markersize=5)
        axes.axvline(0, color=MUTED, linewidth=0.8)
        axes.set_title(title.replace(" and ", " and\n").replace("Light ", "Light\n"), fontsize=8)
        axes.grid(axis="y", visible=False)
        axes.set_yticks(range(len(runs)), labels)
        axes.set_xlim(-3.5, 8)
        axes.set_xticks([0, 5])
    all_axes[0].invert_yaxis()
    figure.supxlabel("Difference from PVcalc, %", fontsize=8.5, color=MUTED, y=-0.06)
    save_figure(figure, "pvcalc_steps")


def draw_months(run: dict) -> None:
    figure, axes = plt.subplots(figsize=(WIDTH, 2.5))
    months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    spread = pd.Series(run["monthly_sd"])
    axes.fill_between(
        months, -spread, spread, color=GRID, linewidth=0, label="One SD between years"
    )
    axes.plot(months, run["monthly_energy"], "o-", color=BLUE, markersize=5, label="Energy")
    axes.plot(months, run["monthly_light"], "s-", color=ORANGE, markersize=4.5,
              label="Light on the panel")  # fmt: skip
    axes.axhline(0, color=NEUTRAL, linewidth=0.8)
    axes.set_ylabel("Helios minus PVcalc, %")
    axes.grid(axis="x", visible=False)
    axes.legend(loc="upper center", bbox_to_anchor=(0.5, 1.2), ncols=3)
    save_figure(figure, "pvcalc_months")


def _roof(run: dict) -> str:
    if run["tilt"] == 0:
        return "Flat"
    side = {0: "north", 90: "east", 180: "south", 270: "west"}[run["azimuth"]]
    return f"{run['tilt']}° {side}"


if __name__ == "__main__":
    main()
