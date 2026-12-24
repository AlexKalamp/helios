"""Where solar energy goes hour by hour: used at once, stored for later, or sold."""

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class EnergyUse:
    """Sums in kWh."""

    used_directly: float
    from_battery: float
    exported: float
    imported: float


def use_energy(
    output_kwh: np.ndarray,
    load_kwh: np.ndarray,
    capacity_kwh: float,
    efficiency: float,
    power_kw: float,
) -> EnergyUse:
    """Hourly energy in, yearly totals out. The battery takes any surplus and gives it back
    as soon as it is needed; it never trades with the grid.

    capacity_kwh is what it can deliver when full. All its losses are counted on charging.
    """
    if output_kwh.shape != load_kwh.shape:
        raise ValueError("Output and load cover different hours")
    direct = np.minimum(output_kwh, load_kwh)
    surplus = output_kwh - load_kwh
    stored = delivered = charged = 0.0
    if capacity_kwh > 0:
        # Plain floats: each hour depends on the one before, and numpy is slower one by one.
        for energy in surplus.tolist():
            if energy > 0:
                taken = min(energy, power_kw, (capacity_kwh - stored) / efficiency)
                stored += taken * efficiency
                charged += taken
            else:
                given = min(-energy, power_kw, stored)
                stored -= given
                delivered += given
    used = float(direct.sum())
    return EnergyUse(
        used_directly=used,
        from_battery=delivered,
        exported=float(output_kwh.sum()) - used - charged,
        imported=float(load_kwh.sum()) - used - delivered,
    )
