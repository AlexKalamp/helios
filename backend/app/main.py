"""FastAPI app: the JSON API, plus the built frontend when it exists."""

from collections.abc import Callable
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import CITIES, EXAMPLE_COSTS, FRONTEND_DIR, ROOF_COVERAGE, default
from app.forecaster import make_forecast
from app.planner import compare_orientations, make_plan
from app.roofs import RoofScanner
from app.schemas import (
    CityOut,
    CostsIn,
    DefaultsResponse,
    ForecastRequest,
    ForecastResponse,
    OptimizeResponse,
    PlanRequest,
    PlanResponse,
    SystemRequest,
    WeatherRequestOut,
)
from app.sources.fetch import NoDataHereError, SourceError, SourceUnavailableError
from app.sources.openmeteo import forecast_request
from app.sources.pvgis import PvgisClient


def create_app(
    pvgis: PvgisClient | None = None,
    frontend_dir: Path = FRONTEND_DIR,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> FastAPI:
    app = FastAPI(title="Helios")
    pvgis = pvgis or PvgisClient()
    roofs = RoofScanner()

    # Plain functions, not async: FastAPI runs them in worker threads, so a slow
    # answer from a weather service does not block other visitors.
    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/defaults")
    def defaults() -> DefaultsResponse:
        return DefaultsResponse(
            system_loss=default("system_loss"),
            temp_coeff=default("temp_coeff"),
            kwp_per_m2=default("kwp_per_m2"),
            roof_coverage=ROOF_COVERAGE,
            example_costs=CostsIn(**EXAMPLE_COSTS),
            cities=[CityOut(**asdict(city)) for city in CITIES],
            forecast_request=WeatherRequestOut(**forecast_request()),
        )

    @app.post("/api/plan")
    def plan(request: PlanRequest) -> PlanResponse:
        return make_plan(pvgis, request.system.to_model(), request.costs.to_model())

    @app.post("/api/optimize")
    def optimize(request: SystemRequest) -> OptimizeResponse:
        return compare_orientations(pvgis, roofs, request.system.to_model())

    @app.post("/api/forecast")
    def forecast(request: ForecastRequest) -> ForecastResponse:
        return make_forecast(request.weather, request.system.to_model(), now())

    @app.exception_handler(RequestValidationError)
    def invalid_input(request: Request, error: RequestValidationError) -> JSONResponse:
        # FastAPI's own answer repeats the input, which fails for NaN: JSON has no such number.
        problems = [{"field": item["loc"], "problem": item["msg"]} for item in error.errors()]
        return JSONResponse({"code": "invalid_input", "detail": problems}, status_code=422)

    @app.exception_handler(SourceError)
    def source_problem(request: Request, error: SourceError) -> JSONResponse:
        if isinstance(error, NoDataHereError):
            status, code = 422, "no_data_here"
        elif isinstance(error, SourceUnavailableError):
            status, code = 503, "weather_unavailable"
        else:
            status, code = 502, "weather_rejected"
        return JSONResponse({"code": code, "detail": str(error)}, status_code=status)

    if frontend_dir.is_dir():
        # Mounted last so that it never hides an /api route.
        app.mount("/", StaticFiles(directory=frontend_dir, html=True), name="frontend")
    return app


app = create_app()
