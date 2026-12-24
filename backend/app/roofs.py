"""Remembers roof comparisons and keeps their memory use in check."""

import threading
from collections import OrderedDict
from collections.abc import Callable

import pandas as pd

from app.config import PVGIS_COORD_DECIMALS
from app.model.optimize import OrientationMap, optimize
from app.model.system import PVSystem
from app.sources.pvgis import TypicalYear

Scan = Callable[[PVSystem, pd.DataFrame, pd.Timedelta], OrientationMap]


class RoofScanner:
    def __init__(self, scan: Scan = optimize, max_kept: int = 200) -> None:
        self._scan = scan
        self._max_kept = max_kept
        self._kept: OrderedDict[tuple, OrientationMap] = OrderedDict()
        # One scan at a time: each needs over 50 MB, and the free server has 512 MB.
        self._lock = threading.Lock()

    def scan(self, system: PVSystem, year: TypicalYear) -> OrientationMap:
        # The result is per kWp and covers every angle, so size and angles are left out.
        key = (
            round(system.latitude, PVGIS_COORD_DECIMALS),
            round(system.longitude, PVGIS_COORD_DECIMALS),
            system.system_loss,
            system.temp_coeff,
            system.inverter_efficiency,
        )
        with self._lock:
            if key not in self._kept:
                self._kept[key] = self._scan(system, year.weather, year.time_offset)
                if len(self._kept) > self._max_kept:
                    self._kept.popitem(last=False)
            self._kept.move_to_end(key)
            return self._kept[key]
