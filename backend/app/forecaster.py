"""Joins the weather forecast and the model to answer the Forecast tab's questions."""

from datetime import datetime

from app.assumptions import assumptions_for
from app.config import FORECAST_DAYS
from app.model.confidence import daily_clearness, energy_range
from app.model.outlook import DayOutlook, daily_outlook, next_days
from app.model.simulate import total_power
from app.model.system import PVSystem
from app.schemas import BestHoursOut, ForecastDayOut, ForecastHourOut, ForecastResponse, WeatherIn
from app.sources.fetch import SourceUnavailableError
from app.sources.openmeteo import parse_forecast


def make_forecast(sent: WeatherIn, sides: list[PVSystem], now: datetime) -> ForecastResponse:
    forecast = parse_forecast(sent.timezone, sent.hourly)
    try:
        weather = next_days(forecast.weather, sent.timezone, now, FORECAST_DAYS)
    except ValueError as error:
        raise SourceUnavailableError(str(error)) from error
    system = sides[0]  # place and losses are the same for all
    kwp = sum(side.kwp for side in sides)
    ac_kw = total_power(sides, weather, forecast.time_offset)
    clearness = daily_clearness(
        weather, system.latitude, system.longitude, forecast.time_offset, sent.timezone
    )
    days = daily_outlook(ac_kw, sent.timezone, now, kwp)
    return ForecastResponse(
        kwp=kwp,
        timezone=sent.timezone,
        retrieved_at=sent.retrieved_at,
        hours=[
            ForecastHourOut(time=time, power_kw=power, cloud_cover=cloud, temp_air=temp)
            for time, power, cloud, temp in zip(
                weather.index, ac_kw, weather["cloud_cover"], weather["temp_air"], strict=True
            )
        ],
        days=[
            _day(day, energy_range(day.energy_kwh, clearness[day.date], days_ahead))
            for days_ahead, day in enumerate(days)
        ],
        assumptions=assumptions_for(system),
    )


def _day(day: DayOutlook, likely: tuple[float, float]) -> ForecastDayOut:
    best = None
    if day.best_start is not None and day.best_end is not None:
        best = BestHoursOut(start=day.best_start, end=day.best_end)
    return ForecastDayOut(
        date=day.date,
        energy_kwh=day.energy_kwh,
        low_kwh=likely[0],
        high_kwh=likely[1],
        best_hours=best,
    )
