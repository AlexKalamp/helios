<img src="assets/icon.svg" width="64" height="64" alt="">

# Helios

Created in [T3 Code](https://t3.codes).

A solar planner and 7-day PV forecast for rooftop systems. **Work in progress:** the planner (yearly yield, best roof direction and tilt, payback) and the 7-day forecast work; next are phone installation and hosting. The full design is in [SPEC.md](SPEC.md).

## Run it locally

Needs Python 3.11+ and Node 22.12+ (or 24+).

```sh
cd frontend
npm install
npm run build
cd ../backend
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'
.venv/bin/uvicorn app.main:app
```

Then open http://127.0.0.1:8000. The API documentation is at `/docs`.

While working on the frontend, keep the backend running and use `npm run dev` in `frontend/` for live reload.

## Tests

No test needs the network.

```sh
cd backend && .venv/bin/pytest
cd frontend && npm test        # logic
cd frontend && npm run e2e     # whole page, needs Google Chrome installed
```

## Data sources

Weather forecast: [Open-Meteo](https://open-meteo.com/), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), converted to solar output by Helios.

Solar radiation and PV reference data: [PVGIS](https://joint-research-centre.ec.europa.eu/photovoltaic-geographical-information-system-pvgis_en) © European Commission, Joint Research Centre.

Map: © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors.
