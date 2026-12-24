"""All model defaults and service settings, in one place.

Everything in ASSUMPTIONS is shown to the user, so each entry names its unit and source.
"""

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Assumption:
    label: str
    value: float
    unit: str
    source: str


ASSUMPTIONS: dict[str, Assumption] = {
    "system_loss": Assumption(
        "System losses (cables, dirt, mismatch, ageing), excluding the inverter",
        0.14,
        "fraction",
        "PVWatts v5 default (14.08 %), rounded",
    ),
    "temp_coeff": Assumption(
        "Power change per degree of cell temperature above 25 °C",
        -0.004,
        "1/°C",
        "Typical crystalline silicon module",
    ),
    "inverter_efficiency": Assumption(
        "Nominal inverter efficiency", 0.96, "fraction", "PVWatts v5 default"
    ),
    "inverter_ac_ratio": Assumption(
        "Inverter AC rating relative to panel peak power",
        1.0,
        "kW/kWp",
        "Helios default: inverter sized to match the panels",
    ),
    "albedo": Assumption("Ground reflectance", 0.25, "fraction", "pvlib default"),
    "glass_refractive_index": Assumption(
        "Refractive index of the panel glass", 1.526, "ratio", "De Soto et al. 2006, via pvlib"
    ),
    "diffuse_transmission": Assumption(
        "Share of diffuse light that gets through the panel glass",
        0.95,
        "fraction",
        "Helios default for the reflection loss of diffuse light",
    ),
    "faiman_u0": Assumption(
        "Panel heat loss, constant part", 25.0, "W/(m²·°C)", "Faiman 2008, via pvlib"
    ),
    "faiman_u1": Assumption(
        "Panel heat loss, wind part", 6.84, "W·s/(m³·°C)", "Faiman 2008, via pvlib"
    ),
    "battery_efficiency": Assumption(
        "Share of the stored energy that a battery gives back",
        0.85,
        "fraction",
        "NREL Annual Technology Baseline",
    ),
    "battery_hours": Assumption(
        "Time a battery needs to charge or empty at full power",
        2.0,
        "hours",
        "Helios default for home batteries",
    ),
    "battery_life": Assumption(
        "Years a battery is expected to last", 15.0, "years", "NREL Annual Technology Baseline"
    ),
    "kwp_per_m2": Assumption(
        "Peak power per square metre of panel, used when you enter an area",
        0.20,
        "kWp/m²",
        "Helios default: 20 % efficient module",
    ),
}

# Starting values for the cost form. They are examples, not claims about current prices.
EXAMPLE_COSTS = {
    "cost_per_kwp": 1200.0,  # €/kWp installed
    "price_per_kwh": 0.20,  # €/kWh bought from the grid
    "export_price_per_kwh": 0.05,  # €/kWh sold to the grid
    "annual_use_kwh": 4000.0,  # kWh a household uses in a year
    "battery_kwh": 5.0,  # usable capacity
    "battery_cost_per_kwh": 500.0,  # €/kWh installed
}


# Where the "covered with panels" slider starts after picking a building: panels on one side of
# a pitched roof, or in spaced rows on a flat one, with room left at the edges. A rough guess
# by Helios; the user sees it and moves it.
ROOF_COVERAGE = 0.35


# Compared with the size the user enters.
BATTERY_SIZES_KWH = (2.5, 5.0, 10.0, 15.0)


@dataclass(frozen=True)
class City:
    name: str
    latitude: float
    longitude: float


# Offered in the form. Their PVGIS data is stored in the image (see app/precache.py),
# so the coordinates have as many decimals as PVGIS_COORD_DECIMALS.
CITIES = (
    City("Heraklion", 35.34, 25.13),
    City("Alexandroupoli", 40.85, 25.87),
    City("Athens", 37.98, 23.73),
    City("Chania", 35.51, 24.02),
    City("Corfu", 39.62, 19.91),
    City("Ioannina", 39.66, 20.85),
    City("Kalamata", 37.04, 22.11),
    City("Larissa", 39.64, 22.42),
    City("Mytilene", 39.11, 26.55),
    City("Patras", 38.24, 21.74),
    City("Rethymno", 35.36, 24.48),
    City("Rhodes", 36.44, 28.22),
    City("Thessaloniki", 40.64, 22.94),
    City("Volos", 39.37, 22.94),
)


def default(key: str) -> float:
    return ASSUMPTIONS[key].value


# Applies to every weather source.
REQUEST_TIMEOUT_S = 30
RETRY_DELAYS_S = (1, 3)

# PVGIS. The unversioned URL still serves the older 5.2 data, so the version is pinned.
PVGIS_URL = "https://re.jrc.ec.europa.eu/api/v5_3"
# Two decimals is about 1 km, finer than the ~5 km satellite grid.
PVGIS_COORD_DECIMALS = 2

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
FORECAST_DAYS = 7
FORECAST_COORD_DECIMALS = 2
# Weather models update every few hours, so an hour-old forecast is still current.
FORECAST_MAX_AGE_S = 3600

# "Best hours" are the sunniest hours in a row, long enough for a washing machine.
BEST_HOURS_COUNT = 3
# Below this share of the panels' rating there is too little to run an appliance on.
BEST_HOURS_MIN_SHARE = 0.10

CACHE_DIR = Path(__file__).parent.parent / ".cache"
# PVGIS answers kept in the repository: the listed cities and the validation study.
BUNDLED_DATA_DIR = Path(__file__).parent.parent / "data" / "pvgis"
# Hourly electricity use of a household, as shares of a year (analysis/study_household.py).
HOUSEHOLD_PROFILE = Path(__file__).parent.parent / "data" / "household_profile.csv.gz"
# PVGIS data only changes with a new PVGIS version.
PVGIS_CACHE_MAX_AGE_S = 180 * 24 * 3600

# Created by `npm run build` in frontend/.
FRONTEND_DIR = Path(__file__).parent.parent.parent / "frontend" / "dist"

# A day's light as a share of a cloudless day decides how trustworthy its forecast is.
CLEAR_FROM = 0.9
CLOUDY_BELOW = 0.6
# Measured at Heraklion over two years, see analysis/study_forecast.py: by days ahead and by
# the type of day in the forecast, the factors between which 8 of 10 outcomes fell.
FORECAST_RANGES = {
    1: {"clear": (0.94, 1.06), "mixed": (0.63, 1.23), "cloudy": (0.37, 1.74)},
    2: {"clear": (0.94, 1.06), "mixed": (0.63, 1.23), "cloudy": (0.37, 1.74)},
    3: {"clear": (0.93, 1.07), "mixed": (0.60, 1.28), "cloudy": (0.38, 1.90)},
    4: {"clear": (0.93, 1.07), "mixed": (0.60, 1.28), "cloudy": (0.38, 1.90)},
    5: {"clear": (0.87, 1.07), "mixed": (0.52, 1.33), "cloudy": (0.44, 2.02)},
    6: {"clear": (0.87, 1.07), "mixed": (0.52, 1.33), "cloudy": (0.44, 2.02)},
}
