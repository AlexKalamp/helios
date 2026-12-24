"""Request and response shapes of the API. Shares are fractions (0.14, not 14 %)."""

from datetime import date, datetime
from typing import Annotated, Self

from pydantic import AwareDatetime, BaseModel, Field, model_validator

from app.config import EXAMPLE_COSTS, default
from app.model.system import PVSystem, kwp_from_area


class SideIn(BaseModel):
    """One side of a roof with panels on it."""

    tilt: float = Field(ge=0, le=90, description="Degrees from horizontal")
    azimuth: float = Field(ge=0, le=360, description="Degrees clockwise from north, 180 = south")
    kwp: float | None = Field(default=None, gt=0, le=1000)
    panel_area_m2: float | None = Field(default=None, gt=0, le=5000)

    @model_validator(mode="after")
    def _one_size(self) -> Self:
        if (self.kwp is None) == (self.panel_area_m2 is None):
            raise ValueError("Give either kwp or panel_area_m2")
        return self


class SystemIn(SideIn):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    system_loss: float = Field(default=default("system_loss"), ge=0, le=0.9)
    temp_coeff: float = Field(default=default("temp_coeff"), ge=-0.02, le=0)
    second: SideIn | None = Field(default=None, description="A second roof side, if any")

    def to_model(self) -> list[PVSystem]:
        """One system per roof side."""
        return [
            PVSystem(
                latitude=self.latitude,
                longitude=self.longitude,
                tilt=side.tilt,
                azimuth=side.azimuth,
                kwp=side.kwp if side.kwp is not None else kwp_from_area(side.panel_area_m2),
                system_loss=self.system_loss,
                temp_coeff=self.temp_coeff,
            )
            for side in (self, self.second)
            if side is not None
        ]


class CostsIn(BaseModel):
    cost_per_kwp: float = Field(default=EXAMPLE_COSTS["cost_per_kwp"], ge=0, le=100_000)
    price_per_kwh: float = Field(default=EXAMPLE_COSTS["price_per_kwh"], ge=0, le=100)
    export_price_per_kwh: float = Field(default=EXAMPLE_COSTS["export_price_per_kwh"], ge=0, le=100)

    annual_use_kwh: float = Field(default=EXAMPLE_COSTS["annual_use_kwh"], ge=0, le=1_000_000)
    battery_kwh: float = Field(
        default=EXAMPLE_COSTS["battery_kwh"], ge=0, le=1000, description="Usable capacity"
    )
    battery_cost_per_kwh: float = Field(
        default=EXAMPLE_COSTS["battery_cost_per_kwh"], ge=0, le=100_000
    )


class PlanRequest(BaseModel):
    system: SystemIn
    costs: CostsIn = CostsIn()


class SystemRequest(BaseModel):
    """For questions where the costs do not matter."""

    system: SystemIn


class WeatherIn(BaseModel):
    """Open-Meteo's answer, fetched by the browser. parse_forecast checks the values."""

    retrieved_at: AwareDatetime
    timezone: str = Field(max_length=64)
    hourly: Annotated[
        dict[str, Annotated[list[float | None], Field(max_length=500)]], Field(max_length=20)
    ]


class ForecastRequest(BaseModel):
    system: SystemIn
    weather: WeatherIn


class AssumptionOut(BaseModel):
    key: str
    label: str
    value: float
    unit: str
    source: str


class EconomicsOut(BaseModel):
    installed_cost: float
    annual_savings: float
    payback_years: float | None


class HouseholdOut(BaseModel):
    used_share: float  # of the solar output, used at home; the rest is sold
    covered_share: float  # of the home's use, covered by solar


class BatteryOut(HouseholdOut):
    """The same with a battery, and what the battery itself changes."""

    capacity_kwh: float
    cost: float
    extra_savings: float  # per year; below zero when storing is worth less than selling
    payback_years: float | None


class PvgisCheckOut(BaseModel):
    annual_kwh: float
    monthly_kwh: list[float]
    year_to_year_sd_kwh: float
    difference: float  # ours relative to PVGIS, as a fraction


class WeatherSourceOut(BaseModel):
    radiation_db: str
    year_min: int
    year_max: int


class PlanResponse(BaseModel):
    kwp: float
    annual_kwh: float
    monthly_kwh: list[float]
    specific_yield: float
    economics: EconomicsOut
    household: HouseholdOut  # without a battery
    batteries: list[BatteryOut]  # by size, including the one asked for
    pvgis: PvgisCheckOut | None  # None when PVGIS could not answer
    weather_source: WeatherSourceOut
    assumptions: list[AssumptionOut]


class BestRoofOut(BaseModel):
    tilt: int
    azimuth: int
    specific_yield: float


class YourRoofOut(BaseModel):
    specific_yield: float
    share_of_best: float


class OptimizeResponse(BaseModel):
    tilts: list[int]
    azimuths: list[int]
    specific_yield: list[list[float]]  # kWh/kWp per year, [tilt][azimuth]
    best: BestRoofOut
    yours: YourRoofOut


class CityOut(BaseModel):
    name: str
    latitude: float
    longitude: float


class WeatherRequestOut(BaseModel):
    """What the browser asks Open-Meteo for; it adds the coordinates."""

    url: str
    params: dict[str, str | int]
    coord_decimals: int
    max_age_s: int


class DefaultsResponse(BaseModel):
    system_loss: float
    temp_coeff: float
    kwp_per_m2: float
    roof_coverage: float
    example_costs: CostsIn
    cities: list[CityOut]
    forecast_request: WeatherRequestOut


class ForecastHourOut(BaseModel):
    time: datetime  # start of the hour, UTC
    power_kw: float  # mean over the hour
    cloud_cover: float
    temp_air: float


class BestHoursOut(BaseModel):
    start: datetime
    end: datetime


class ForecastDayOut(BaseModel):
    date: date  # local date at the system
    energy_kwh: float
    low_kwh: float  # 8 of 10 past days like this one ended between low and high
    high_kwh: float
    best_hours: BestHoursOut | None


class ForecastResponse(BaseModel):
    kwp: float
    timezone: str
    retrieved_at: datetime
    hours: list[ForecastHourOut]
    days: list[ForecastDayOut]
    assumptions: list[AssumptionOut]
