"""Study 3: how yield and payback react to each input, one at a time. Needs no network."""

import math
import tempfile
from dataclasses import replace
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from app import bundle
from app.config import BUNDLED_DATA_DIR, EXAMPLE_COSTS
from app.model.economics import CostInputs, payback
from app.model.household import household_load
from app.model.optimize import optimize, orientation_yields
from app.model.simulate import annual_yield, simulate
from app.model.system import PVSystem
from app.sources.cache import JsonCache
from app.sources.household import load_profile
from app.sources.pvgis import PvgisClient
from style import BLUE, MUTED, ORANGE, WIDTH, save_figure, save_results

SYSTEM = PVSystem(latitude=35.34, longitude=25.13, tilt=30, azimuth=180, kwp=5)
COSTS = {
    name: EXAMPLE_COSTS[name] for name in ("cost_per_kwp", "price_per_kwh", "export_price_per_kwh")
}
ANNUAL_USE = EXAMPLE_COSTS["annual_use_kwh"]

# Label, field, low, high. The ranges are judgements about what a home owner may face.
SYSTEM_CHANGES = [
    ("Tilt 10° / 50°", "tilt", 10, 50),
    ("Facing east / west", "azimuth", 90, 270),
    ("System losses 20 % / 8 %", "system_loss", 0.20, 0.08),
    ("Temperature coefficient −0.5 / −0.3 %/°C", "temp_coeff", -0.005, -0.003),
]
COST_CHANGES = [
    ("Electricity price 0.15 / 0.25 €/kWh", "price_per_kwh", 0.15, 0.25),
    ("Electricity use 2000 / 8000 kWh a year", "annual_use_kwh", 2000, 8000),
    ("Installed cost 1500 / 900 €/kWp", "cost_per_kwp", 1500, 900),
    ("Export price 0 / 0.10 €/kWh", "export_price_per_kwh", 0.0, 0.10),
]


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        bundle.unpack(BUNDLED_DATA_DIR, Path(folder))
        year = PvgisClient(cache=JsonCache(Path(folder), math.inf)).tmy(
            SYSTEM.latitude, SYSTEM.longitude
        )

    def outcome(system: PVSystem, **changes: float) -> tuple[float, float]:
        """Yearly energy and payback, with the share used at home worked out for each case."""
        costs = COSTS | {"annual_use_kwh": ANNUAL_USE} | changes
        ac_kw = simulate(system, year.weather, year.time_offset)["ac_kw"]
        load = household_load(
            ac_kw.index, system.latitude, system.longitude, load_profile(),
            costs.pop("annual_use_kwh"),
        )  # fmt: skip
        kwh = annual_yield(ac_kw, system.kwp).annual_kwh
        used = float(np.minimum(ac_kw.to_numpy(), load).sum()) / kwh
        years = payback(kwh, system.kwp, CostInputs(self_consumption=used, **costs)).payback_years
        return kwh, years

    base_kwh, base_years = outcome(SYSTEM)
    rows = []
    for label, field, low, high in SYSTEM_CHANGES:
        cases = [outcome(replace(SYSTEM, **{field: value})) for value in (low, high)]
        kwh, years = map(list, zip(*cases, strict=True))
        rows.append(_row(label, field, kwh, years, base_kwh))
    for label, field, low, high in COST_CHANGES:
        years = [outcome(SYSTEM, **{field: value})[1] for value in (low, high)]
        rows.append(_row(label, field, [base_kwh] * 2, years, base_kwh))

    tilts, azimuths = list(range(0, 91, 5)), list(range(0, 361, 15))
    by_tilt = orientation_yields(SYSTEM, year.weather, year.time_offset, [(t, 180) for t in tilts])
    by_azimuth = orientation_yields(
        SYSTEM, year.weather, year.time_offset, [(30, a % 360) for a in azimuths]
    )
    best = optimize(SYSTEM, year.weather, year.time_offset)
    save_results(
        "sensitivity",
        {
            "base_kwh": base_kwh,
            "base_payback_years": base_years,
            "best_tilt": best.best_tilt,
            "best_azimuth": best.best_azimuth,
            "base_share_of_best": 100 * base_kwh / SYSTEM.kwp / best.best_specific_yield,
            "rows": rows,
            "by_tilt": dict(zip(map(str, tilts), by_tilt, strict=True)),
            "by_azimuth": dict(zip(map(str, azimuths), by_azimuth, strict=True)),
        },
    )
    draw_orientation(tilts, by_tilt, azimuths, by_azimuth, best.best_specific_yield)
    draw_payback(rows, base_years)


def _row(label: str, field: str, kwh: list[float], years: list[float], base_kwh: float) -> dict:
    return {
        "label": label,
        "field": field,
        "yield_change": [100 * (value / base_kwh - 1) for value in kwh],
        "payback_years": years,
    }


def draw_orientation(
    tilts: list[int], by_tilt: list[float], azimuths: list[int], by_azimuth: list[float],
    best: float,
) -> None:  # fmt: skip
    figure, (left, right) = plt.subplots(1, 2, figsize=(WIDTH, 2.3), sharey=True)
    left.plot(tilts, [100 * value / best for value in by_tilt], color=BLUE)
    left.set_title("Facing south, by tilt")
    left.set_xticks(range(0, 91, 15), [f"{t}°" for t in range(0, 91, 15)])
    right.plot(azimuths, [100 * value / best for value in by_azimuth], color=BLUE)
    right.set_title("Tilted 30°, by direction")
    right.set_xticks(range(0, 361, 90), ["North", "East", "South", "West", "North"])
    left.set_ylim(50, 102)
    left.set_ylabel("Yield, % of the best roof")
    save_figure(figure, "sensitivity_orientation")


def _overlapping(years: list[float], base: float) -> bool:
    """Both markers on the same side of the line and too close for two labels."""
    same_side = (years[0] >= base) == (years[1] >= base)
    return same_side and abs(years[0] - years[1]) < 0.6


def draw_payback(rows: list[dict], base: float) -> None:
    rows = sorted(rows, key=lambda row: abs(row["payback_years"][1] - row["payback_years"][0]))
    figure, axes = plt.subplots(figsize=(WIDTH, 2.9))
    for row, item in enumerate(rows):
        for value, color in zip(item["payback_years"], (ORANGE, BLUE), strict=True):
            axes.plot([base, value], [row, row], color=color, linewidth=2)
            axes.plot(value, row, "o", color=color, markersize=6)
            if value == min(item["payback_years"]) and _overlapping(item["payback_years"], base):
                continue  # one label for both
            text = f"{value:.1f}"
            if _overlapping(item["payback_years"], base):
                text = " / ".join(f"{years:.1f}" for years in item["payback_years"])
            axes.annotate(
                text, (value, row), xytext=(7 if value >= base else -7, 0),
                textcoords="offset points", va="center", fontsize=7.5,
                ha="left" if value >= base else "right",
            )  # fmt: skip
    axes.axvline(base, color=MUTED, linewidth=0.8)
    axes.set_yticks(range(len(rows)), [row["label"] for row in rows])
    axes.margins(x=0.1)
    axes.grid(axis="y", visible=False)
    handles = [plt.Line2D([], [], color=c, marker="o", markersize=6) for c in (ORANGE, BLUE)]
    axes.legend(handles, ["First value", "Second value"], loc="upper center",
                bbox_to_anchor=(0.3, 1.14), ncols=2)  # fmt: skip
    axes.set_xlabel(f"Simple payback, years (line: the example case, {base:.1f} years)")
    save_figure(figure, "sensitivity_payback")


if __name__ == "__main__":
    main()
