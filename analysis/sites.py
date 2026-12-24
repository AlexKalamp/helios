"""Places and period of the forecast study."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Site:
    name: str
    latitude: float
    longitude: float


# Heraklion is the study itself; the other two test whether its results hold elsewhere.
SITES = (
    Site("Heraklion", 35.34, 25.13),
    Site("Athens", 37.98, 23.73),
    Site("Thessaloniki", 40.64, 22.94),
)

# Two full years, so that every season counts equally. One day more at each end: the
# persistence baseline needs the day before, and local days start before UTC days.
STUDY_START = "2024-11-29"
STUDY_END = "2026-12-01"
FIRST_DAY = "2024-12-01"
LAST_DAY = "2026-11-30"
