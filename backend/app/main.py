"""FastAPI app: the JSON API, plus the built frontend when it exists."""

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import EXAMPLE_COSTS, FRONTEND_DIR, default
from app.planner import compare_orientations, make_plan
from app.schemas import (
    CostsIn,
    DefaultsResponse,
    OptimizeRequest,
    OptimizeResponse,
    PlanRequest,
    PlanResponse,
)
from app.sources.fetch import NoDataHereError, SourceError, SourceUnavailableError
from app.sources.pvgis import PvgisClient


def create_app(client: PvgisClient | None = None, frontend_dir: Path = FRONTEND_DIR) -> FastAPI:
    app = FastAPI(title="Helios")
    pvgis = client or PvgisClient()

    # Plain functions, not async: FastAPI runs them in worker threads, so a slow
    # PVGIS answer does not block other visitors.
    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/defaults")
    def defaults() -> DefaultsResponse:
        return DefaultsResponse(
            system_loss=default("system_loss"),
            temp_coeff=default("temp_coeff"),
            kwp_per_m2=default("kwp_per_m2"),
            example_costs=CostsIn(**EXAMPLE_COSTS),
        )

    @app.post("/api/plan")
    def plan(request: PlanRequest) -> PlanResponse:
        return make_plan(pvgis, request.system.to_model(), request.costs.to_model())

    @app.post("/api/optimize")
    def optimize(request: OptimizeRequest) -> OptimizeResponse:
        return compare_orientations(pvgis, request.system.to_model())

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
