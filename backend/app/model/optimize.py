"""Annual yield for every roof direction and tilt, and the best combination."""

from collections.abc import Sequence
from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

from app.model import pipeline
from app.model.simulate import check_weather, power
from app.model.system import PVSystem

TILTS = tuple(range(0, 91, 10))
AZIMUTHS = tuple(range(0, 360, 15))
# Orientations simulated together. Larger is faster but needs more memory.
BATCH_SIZE = 24


@dataclass(frozen=True)
class OrientationMap:
    tilts: tuple[int, ...]
    azimuths: tuple[int, ...]
    specific_yield: list[list[float]]  # kWh/kWp per year, [tilt][azimuth]
    best_tilt: int
    best_azimuth: int
    best_specific_yield: float


def optimize(
    system: PVSystem, weather: pd.DataFrame, time_offset: pd.Timedelta = pipeline.NO_OFFSET
) -> OrientationMap:
    """Scan a coarse grid, then look more closely around its best point."""

    def scan(orientations: list[tuple[int, int]]) -> dict[tuple[int, int], float]:
        yields = orientation_yields(system, weather, time_offset, orientations)
        return dict(zip(orientations, yields, strict=True))

    # Direction is meaningless for a flat panel, so tilt 0 is computed once.
    grid = scan([(0, 0)] + [(t, a) for t in TILTS if t > 0 for a in AZIMUTHS])
    tilt, azimuth = max(grid, key=grid.get)
    nearby = {
        (t, a % 360)
        for t in range(max(tilt - 8, 0), min(tilt + 8, 90) + 1, 2)
        for a in range(azimuth - 10, azimuth + 11, 5)
    }
    candidates = grid | scan(sorted(nearby))
    best = max(candidates, key=candidates.get)
    return OrientationMap(
        tilts=TILTS,
        azimuths=AZIMUTHS,
        specific_yield=[[grid[(t, a if t > 0 else 0)] for a in AZIMUTHS] for t in TILTS],
        best_tilt=best[0],
        best_azimuth=best[1],
        best_specific_yield=candidates[best],
    )


def orientation_yields(
    system: PVSystem,
    weather: pd.DataFrame,
    time_offset: pd.Timedelta,
    orientations: Sequence[tuple[float, float]],
) -> list[float]:
    """Annual kWh per kWp for each (tilt, azimuth); the system's own angles are ignored."""
    check_weather(weather)
    per_kwp = replace(system, kwp=1)
    # Dark hours make no energy, and the sun's position is the same for every roof.
    lit = weather[weather["ghi"] > 0]
    sun = pipeline.solar_position(lit.index, system.latitude, system.longitude, time_offset)

    yields: list[float] = []
    for start in range(0, len(orientations), BATCH_SIZE):
        batch = np.array(orientations[start : start + BATCH_SIZE], dtype=float)
        rows = np.tile(np.arange(len(lit)), len(batch))
        tilt, azimuth = np.repeat(batch, len(lit), axis=0).T
        ac = power(per_kwp, lit.iloc[rows], sun.iloc[rows], tilt, azimuth)["ac_kw"]
        yields += ac.to_numpy().reshape(len(batch), len(lit)).sum(axis=1).tolist()
    return yields
