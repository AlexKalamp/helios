"""Study 2: how good the forecast is, against satellite observations. Needs no network.

Both sides run through the same PV model, so the differences come from the weather
forecast alone and not from the model.
"""

import sys
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

from app.config import CLEAR_FROM, CLOUDY_BELOW
from app.model import pipeline
from app.model.confidence import daily_clearness, day_type
from app.model.simulate import simulate
from app.model.system import PVSystem
from metrics import range_quantiles, range_score, scores, skill_interval
from sites import FIRST_DAY, LAST_DAY, SITES, Site
from style import BLUE, MUTED, NEUTRAL, ORANGE, PURPLE, WIDTH, save_figure, save_results

DATA = Path(__file__).parent / "data"
TIMEZONE = "Europe/Athens"
MIDDLE_OF_HOUR = pd.Timedelta(minutes=30)
LEADS = range(1, 8)
SHOWN_LEADS = range(1, 7)  # the app shows today and the six days after it
# Two leads share a range: cloudy days are few, and single leads gave erratic limits.
LEAD_GROUPS = ((1, 2), (3, 4), (5, 6))
COVERAGE = 0.8
RADIATION = ["ghi", "dni", "dhi"]
SURFACE = ["temp_air", "wind_speed"]
TYPES = ("clear", "mixed", "cloudy")
SPLIT = pd.Timestamp("2025-12-01").date()  # ranges are fitted before this day, tested after


def main() -> None:
    days = {site.name: load_days(site) for site in SITES if _available(site)}
    study = days["Heraklion"]
    first = [day for day in study.index if day < SPLIT]
    second = [day for day in study.index if day >= SPLIT]
    trial = fit(study.loc[first])
    final = fit(study)
    results = {
        "days": len(study),
        "type_counts": study["type"].value_counts().to_dict(),
        "clear_from": CLEAR_FROM,
        "cloudy_below": CLOUDY_BELOW,
        "by_lead": {str(lead): evaluate(study, lead) for lead in LEADS},
        "by_type": {
            name: evaluate(study[study["type"] == name], 1) | {"days": int(sum(study.type == name))}
            for name in TYPES
        },
        "skill_interval": skill_interval(
            study["energy_1"], study["persistence_1"], study["energy"], block=7
        ),
        "ranges": {str(lead): final[lead] for lead in SHOWN_LEADS},
        "coverage": {
            "Heraklion, second year": covered(study.loc[second], trial),
            **{name: covered(table, final) for name, table in days.items() if name != "Heraklion"},
        },
        "other_sites": {
            name: evaluate(table, 1) for name, table in days.items() if name != "Heraklion"
        },
        "sky_models": sky_models(SITES[0]),
    }
    save_results("forecast", results)
    draw_leads(results["by_lead"])
    draw_types(study)
    draw_ranges(results["ranges"])


def load_days(site: Site) -> pd.DataFrame:
    """One row per local day: observed and forecast energy and light, and the day's type."""
    satellite = _hours(site, "satellite")[RADIATION]
    surface = _instant(_hours(site, "surface"))
    observed = _daily(site, satellite.join(surface).iloc[1:])
    table = pd.DataFrame(
        {
            "energy": observed["energy"],
            "light": observed["light"],
            "type": observed["clearness"].map(day_type),
        }
    )
    forecasts = _hours(site, "forecast")
    for lead in LEADS:
        run = forecasts[[f"{name}_{lead}" for name in RADIATION + SURFACE]]
        run = run.set_axis(RADIATION + SURFACE, axis=1)
        run[SURFACE] = _instant(run[SURFACE])
        daily = _daily(site, run.iloc[1:])
        table[f"energy_{lead}"] = daily["energy"]
        table[f"light_{lead}"] = daily["light"]
        table[f"type_{lead}"] = daily["clearness"].map(day_type)
        # What was known just as long before: the last day already over.
        table[f"persistence_{lead}"] = table["energy"].shift(lead)
        table[f"light_persistence_{lead}"] = table["light"].shift(lead)
    first, last = pd.Timestamp(FIRST_DAY).date(), pd.Timestamp(LAST_DAY).date()
    # Persistence several days ahead has no value for the first days of the record.
    return table.loc[first:last].dropna()


def _available(site: Site) -> bool:
    return (DATA / f"{site.name.lower()}_forecast.csv.gz").exists()


def _hours(site: Site, kind: str) -> pd.DataFrame:
    table = pd.read_csv(DATA / f"{site.name.lower()}_{kind}.csv.gz", index_col=0, parse_dates=True)
    if table.isna().any().any():
        raise SystemExit(f"{site.name} {kind}: {int(table.isna().sum().sum())} missing values")
    # Open-Meteo labels a mean by the end of its hour, our model by the start.
    return table.set_axis(table.index - pd.Timedelta(hours=1))


def _instant(surface: pd.DataFrame) -> pd.DataFrame:
    """Values at a moment, turned into means over the hour before it."""
    return surface.rolling(2).mean()


def _daily(site: Site, weather: pd.DataFrame) -> pd.DataFrame:
    system = PVSystem(site.latitude, site.longitude, tilt=30, azimuth=180, kwp=1)
    hourly = simulate(system, weather, MIDDLE_OF_HOUR)
    days = weather.index.tz_convert(TIMEZONE).date
    return pd.DataFrame(
        {
            "energy": hourly["ac_kw"].groupby(days).sum(),
            "light": weather["ghi"].groupby(days).sum() / 1000,
            "clearness": daily_clearness(
                weather, site.latitude, site.longitude, MIDDLE_OF_HOUR, TIMEZONE
            ),
        }
    )


def evaluate(days: pd.DataFrame, lead: int) -> dict:
    result = {}
    for quantity, naive in (("energy", "persistence"), ("light", "light_persistence")):
        forecast = scores(days[f"{quantity}_{lead}"], days[quantity])
        persistence = scores(days[f"{naive}_{lead}"], days[quantity])
        result[quantity] = {
            "forecast": forecast,
            "persistence": persistence,
            # 1 is perfect, 0 is no better than repeating the last known day.
            "skill": 1 - forecast["mae"] / persistence["mae"],
        }
    return result


def fit(days: pd.DataFrame) -> dict[int, dict[str, tuple[float, float]]]:
    """Ranges by lead and by the type of day that was forecast, as the app will know it."""
    ranges = {}
    for group in LEAD_GROUPS:
        pooled = range_quantiles(
            pd.concat([days[f"energy_{lead}"] for lead in group], ignore_index=True),
            pd.concat([days["energy"]] * len(group), ignore_index=True),
            pd.concat([days[f"type_{lead}"] for lead in group], ignore_index=True),
            COVERAGE,
        )
        ranges |= dict.fromkeys(group, pooled)
    return ranges


def covered(days: pd.DataFrame, ranges: dict) -> dict[str, float]:
    return {
        str(lead): range_score(
            days[f"energy_{lead}"], days["energy"], days[f"type_{lead}"], ranges[lead]
        )
        for lead in SHOWN_LEADS
    }


def sky_models(site: Site) -> dict:
    """Light on a 30 degree south roof by season: Perez against an isotropic sky."""
    weather = _hours(site, "satellite")[RADIATION].join(_instant(_hours(site, "surface"))).iloc[1:]
    sun = pipeline.solar_position(weather.index, site.latitude, site.longitude, MIDDLE_OF_HOUR)
    light = {
        model: pipeline.plane_of_array(weather, sun, 30, 180, model)["poa_global"]
        for model in ("perez", "isotropic")
    }
    months = {"winter": (12, 1, 2), "summer": (6, 7, 8), "year": range(1, 13)}
    return {
        name: 100
        * float(
            light["perez"][weather.index.month.isin(chosen)].sum()
            / light["isotropic"][weather.index.month.isin(chosen)].sum()
            - 1
        )
        for name, chosen in months.items()
    }


def draw_leads(by_lead: dict) -> None:
    figure, axes = plt.subplots(figsize=(WIDTH, 2.6))
    for key, color, label in (
        ("persistence", NEUTRAL, "Repeat the last known day"),
        ("forecast", BLUE, "Forecast"),
    ):
        values = [by_lead[str(lead)]["energy"][key]["mae"] for lead in LEADS]
        axes.plot(list(LEADS), values, "o-", color=color, markersize=5)
        axes.annotate(label, (7, values[-1]), xytext=(8, 0), textcoords="offset points",
                      va="center")  # fmt: skip
    axes.set_ylim(bottom=0)
    axes.set_xlabel("Days ahead")
    axes.set_ylabel("Mean error, kWh/kWp per day")
    axes.grid(axis="x", visible=False)
    save_figure(figure, "forecast_leads")


def draw_types(days: pd.DataFrame) -> None:
    figure, all_axes = plt.subplots(1, 2, figsize=(WIDTH, 3.1), sharey=True, sharex=True)
    colors = dict(zip(TYPES, (ORANGE, PURPLE, BLUE), strict=True))
    markers = dict(zip(TYPES, "o^s", strict=True))
    top = max(days["energy"].max(), days["energy_1"].max()) * 1.05
    for axes, column, title in (
        (all_axes[0], "energy_1", "Forecast, one day ahead"),
        (all_axes[1], "persistence_1", "Repeat the day before"),
    ):
        axes.plot([0, top], [0, top], color=MUTED, linewidth=0.8)
        for name in TYPES:
            chosen = days[days["type"] == name]
            axes.scatter(chosen[column], chosen["energy"], s=11, color=colors[name],
                         marker=markers[name], alpha=0.6, linewidths=0,
                         label=f"{name.capitalize()} day")  # fmt: skip
        axes.set_title(title)
        axes.set_xlabel("Predicted, kWh/kWp")
        axes.set_aspect("equal")
    all_axes[0].set_ylabel("Observed, kWh/kWp")
    all_axes[0].legend(loc="upper left", handletextpad=0.1)
    save_figure(figure, "forecast_scatter")


def draw_ranges(ranges: dict) -> None:
    figure, all_axes = plt.subplots(1, 3, figsize=(WIDTH, 2.3), sharey=True)
    for axes, name in zip(all_axes, TYPES, strict=True):
        for lead in SHOWN_LEADS:
            low, high = ranges[str(lead)][name]
            axes.plot([lead, lead], [100 * low, 100 * high], color=BLUE, linewidth=6,
                      solid_capstyle="butt")  # fmt: skip
        axes.axhline(100, color=MUTED, linewidth=0.8)
        axes.set_title(f"{name.capitalize()} day forecast")
        axes.set_xticks(list(SHOWN_LEADS))
        axes.grid(axis="x", visible=False)
    all_axes[1].set_xlabel("Days ahead")
    all_axes[0].set_ylabel("Outcome, % of the forecast")
    save_figure(figure, "forecast_ranges")


if __name__ == "__main__":
    sys.exit(main())
