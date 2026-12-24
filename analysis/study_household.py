"""Study 4: how much solar energy a home uses itself. Needs no network.

A profile averaged over millions of homes is smooth, but real homes use power in bursts, so
the average makes solar look better than it is. This study measures by how much in 11 Greek
homes, adds bursts of the right strength to the average, and writes the profile the app uses.
"""

import gzip
import math
import tempfile
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from app import bundle
from app.config import BUNDLED_DATA_DIR, HOUSEHOLD_PROFILE, default
from app.model.battery import use_energy
from app.model.household import household_load
from app.model.simulate import simulate
from app.model.system import PVSystem
from app.planner import make_plan
from app.schemas import CostsIn
from app.sources.cache import JsonCache
from app.sources.household import load_profile
from app.sources.pvgis import PvgisClient
from style import BLUE, MUTED, ORANGE, WIDTH, save_figure, save_results

DATA = Path(__file__).parent / "data"
ATHENS = PVSystem(latitude=37.98, longitude=23.73, tilt=30, azimuth=180, kwp=1)
HERAKLION = PVSystem(latitude=35.34, longitude=25.13, tilt=30, azimuth=180, kwp=5)
ANNUAL_USES = (2000, 4000, 8000)

# Solar output relative to the home's use, and battery size in days of use.
RATIOS = (0.5, 1.0, 2.0, 3.0)
BATTERIES = (0.0, 0.5)
# The data set says its clock is UTC+3, but its use peaks at 18:00 and bottoms out at
# midnight, which looks like UTC. Everything is done both ways and averaged.
CLOCKS = (3, 0)
STEPS = 4  # the homes were measured every 15 minutes
SPREADS = np.arange(0.0, 1.51, 0.1)
SEED = 0


def read_homes() -> tuple[np.ndarray, np.ndarray]:
    """kWh per quarter of an hour as [home, day, step], and the day of the year."""
    table = pd.read_csv(DATA / "greek_homes_2023.csv.gz").set_index(["house", "date"])
    homes = table.index.unique("house")
    energy = np.stack([table.loc[home].to_numpy() for home in homes]) / 1000 / STEPS
    days = pd.DatetimeIndex(table.loc[homes[0]].index).day_of_year.to_numpy() - 1
    return energy, days


def average_profile() -> np.ndarray:
    """The official Spanish profile as shares per UTC hour of a year."""
    table = pd.read_csv(DATA / "spain_profile_2026.csv.gz")
    # In order of time, starting at midnight Spanish winter time, which is 23:00 UTC.
    return np.roll(table["share"].to_numpy(), -1)


def bursts(days: int, daily: float, hourly: float, rng: np.random.Generator) -> np.ndarray:
    """Random factors [day, hour] around 1: busy and quiet days, busy and quiet hours."""

    def factors(spread: float, shape: tuple[int, int]) -> np.ndarray:
        return np.exp(spread * rng.standard_normal(shape) - spread**2 / 2)

    return factors(daily, (days, 1)) * factors(hourly, (days, 24))


def solar_steps(output: np.ndarray, days: np.ndarray, clock: int, steps: int) -> np.ndarray:
    """Solar output for each step of the given local days."""
    hours = (days[:, None] * 24 + np.repeat(np.arange(24), steps) - clock) % len(output)
    return output[hours].ravel() / steps


def own_use(solar: np.ndarray, load: np.ndarray, steps: int) -> np.ndarray:
    """Share of the solar output used in the home, as [ratio, battery]."""
    per_day = load.sum() / (len(load) / 24 / steps)
    result = np.empty((len(RATIOS), len(BATTERIES)))
    for i, ratio in enumerate(RATIOS):
        output = solar * ratio * load.sum() / solar.sum()
        for j, days_of_use in enumerate(BATTERIES):
            capacity = days_of_use * per_day
            power = capacity / default("battery_hours") / steps
            used = use_energy(output, load, capacity, default("battery_efficiency"), power)
            result[i, j] = (used.used_directly + used.from_battery) / output.sum()
    return result


def daily_spread(homes: np.ndarray, days: np.ndarray) -> float:
    """How much a home's days differ within a month, as the spread of a log-normal."""
    month = (pd.Timestamp("2023-01-01") + pd.to_timedelta(days, unit="D")).month
    daily = pd.DataFrame(np.log(homes.sum(axis=2)).T)
    return float(np.sqrt(daily.groupby(month).var().to_numpy().mean()))


def measure(
    output: np.ndarray,
    homes: np.ndarray,
    days: np.ndarray,
    spreads: tuple[float, float] | None = None,
) -> dict:
    """Own use of the homes and of their average, fitting the bursts unless they are given."""
    typical = (homes / homes.sum(axis=(1, 2), keepdims=True)).mean(axis=0)
    typical = typical.reshape(len(days), 24, STEPS).sum(axis=2)
    daily = spreads[0] if spreads else daily_spread(homes, days)

    def simulated(hourly: float) -> np.ndarray:
        rng = np.random.default_rng(SEED)
        results = []
        for clock in CLOCKS:
            solar = solar_steps(output, days, clock, 1)
            for _ in range(5 if hourly else 1):
                noise = bursts(len(days), daily if hourly else 0.0, hourly, rng)
                results.append(own_use(solar, (typical * noise).ravel(), 1))
        return np.mean(results, axis=0)

    real = np.array(
        [
            [
                own_use(solar_steps(output, days, clock, STEPS), home.ravel(), STEPS)
                for home in homes
            ]
            for clock in CLOCKS
        ]
    )
    target = real.mean(axis=(0, 1))
    candidates = [0.0, spreads[1]] if spreads else SPREADS.tolist()
    options = {spread: simulated(spread) for spread in candidates}
    # Without bursts is only there to compare with, never the choice when spreads are given.
    best = (
        spreads[1]
        if spreads
        else min(options, key=lambda spread: ((options[spread] - target) ** 2).sum())
    )
    return {
        "homes": len(homes),
        "days": len(days),
        "daily_spread": daily,
        "hourly_spread": best,
        "ratios": RATIOS,
        "battery_days": BATTERIES,
        "measured": target.tolist(),
        "measured_lowest": real.min(axis=(0, 1)).tolist(),
        "measured_highest": real.max(axis=(0, 1)).tolist(),
        "average_profile": options[0.0].tolist(),
        "with_bursts": options[best].tolist(),
        "measured_by_clock": {
            f"UTC+{clock}": real[i].mean(axis=0).tolist() for i, clock in enumerate(CLOCKS)
        },
    }


def held_out_errors(output: np.ndarray, homes: np.ndarray, days: np.ndarray) -> list[float]:
    """Largest error on one half of the homes with bursts fitted on the other half."""
    halves = [homes[::2], homes[1::2]]
    errors = []
    for fitted, tested in (halves, halves[::-1]):
        spreads = measure(output, fitted, days)
        test = measure(output, tested, days, (spreads["daily_spread"], spreads["hourly_spread"]))
        errors.append(float(np.abs(np.subtract(test["with_bursts"], test["measured"])).max()))
    return errors


def app_profile_shares(output: np.ndarray, days: np.ndarray) -> list:
    """The same shares with the profile the app uses, on the same days, in Athens."""
    hours = (days[:, None] * 24 + np.arange(24)).ravel()
    times = pd.Timestamp("2023-01-01", tz="UTC") + pd.to_timedelta(hours, unit="h")
    load = household_load(
        pd.DatetimeIndex(times), ATHENS.latitude, ATHENS.longitude, load_profile(), 1
    )
    return own_use(output[hours], load, 1).tolist()


def household_profile(daily: float, hourly: float) -> np.ndarray:
    """The average profile with bursts. Each month keeps its share of the year."""
    average = average_profile()
    noisy = average * bursts(365, daily, hourly, np.random.default_rng(SEED)).ravel()
    month = pd.date_range("2023-01-01", periods=len(average), freq="h").month
    monthly = pd.Series(average).groupby(month).sum() / pd.Series(noisy).groupby(month).sum()
    profile = noisy * monthly.loc[month].to_numpy()
    return profile / profile.sum()


def example(client: PvgisClient, annual_use_kwh: float) -> dict:
    """The app's own answer for its example system, for one yearly electricity use."""
    plan = make_plan(client, [HERAKLION], CostsIn(annual_use_kwh=annual_use_kwh))
    return {
        "payback_years": plan.economics.payback_years,
        "without": plan.household.model_dump(),
        "batteries": [battery.model_dump() for battery in plan.batteries],
    }


def draw(result: dict) -> None:
    figure, panels = plt.subplots(1, 2, figsize=(WIDTH, 2.6), sharey=True)
    for column, (axes, title) in enumerate(
        zip(panels, ("Without a battery", "With a battery for half a day"), strict=True)
    ):
        def percent(name: str, column: int = column) -> np.ndarray:
            return 100 * np.array(result[name])[:, column]

        axes.fill_between(RATIOS, percent("measured_lowest"), percent("measured_highest"),
                          color=MUTED, alpha=0.18, linewidth=0, label="All homes")  # fmt: skip
        axes.plot(RATIOS, percent("measured"), "o-", color=MUTED, label="Homes, mean")
        axes.plot(RATIOS, percent("average_profile"), color=ORANGE, label="Average profile")
        axes.plot(RATIOS, percent("app_profile"), color=BLUE, label="Helios")
        axes.set_title(title)
        axes.set_xlabel("Solar output / electricity use")
    panels[0].set_ylabel("Solar energy used at home, %")
    panels[0].set_ylim(0, 100)
    panels[1].legend()
    save_figure(figure, "household_own_use")


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        bundle.unpack(BUNDLED_DATA_DIR, Path(folder))
        client = PvgisClient(cache=JsonCache(Path(folder), math.inf))
        year = client.tmy(ATHENS.latitude, ATHENS.longitude)
        output = simulate(ATHENS, year.weather, year.time_offset)["ac_kw"].to_numpy()
        homes, days = read_homes()
        result = measure(output, homes, days)
        profile = household_profile(result["daily_spread"], result["hourly_spread"])
        text = "".join(f"{share:.6e}\n" for share in profile)
        HOUSEHOLD_PROFILE.write_bytes(gzip.compress(text.encode(), 9, mtime=0))
        examples = {str(use): example(client, use) for use in ANNUAL_USES}
    result["held_out_errors"] = held_out_errors(output, homes, days)
    result["app_profile"] = app_profile_shares(output, days)
    save_results("household", result | {"examples": examples})
    draw(result)


if __name__ == "__main__":
    main()
