<img src="frontend/public/icon.svg" width="64" height="64" alt="">

# Helios

[![Tests](https://github.com/AlexKalamp/helios/actions/workflows/tests.yml/badge.svg)](https://github.com/AlexKalamp/helios/actions/workflows/tests.yml)

**Try it: [helios-inkt.onrender.com](https://helios-inkt.onrender.com)** (the free server sleeps when idle, so the first visit can take about a minute)

What would solar panels make on your roof, and how much this week? Click your building on the map or draw your roof, or type in the location, direction, tilt and size. Panels can be on one or two sides of the roof. Helios shows:

- the energy per month and year, compared with the best possible roof at that spot,
- how much of it your home would use itself, and how long the system takes to pay for itself with your own prices,
- what a battery would change, and whether it is worth its cost,
- the output for the next 7 days and the best hours to run heavy appliances.

It runs in the browser and can be installed on a phone. A system can be shared as a link; its details stay in the part of the address that browsers do not send to servers. Every result lists the assumptions behind it, and yearly totals are checked against the European Commission's PVGIS calculator.

![The planner: roof description on the left, yearly yield and monthly chart on the right](assets/screenshot.png)

## How good is it?

The studies in [analysis/](analysis) test the model against other sources:

- **Yearly yield:** 1.8% above PVGIS's own calculator on average, for south-facing roofs in 14 Greek cities (from −0.4% to +3.6%). Most of the gap comes from how the two treat heat and weak light.
- **Forecast:** for tomorrow, off by 10% of an average day's output at Heraklion over two years. That is 42% better than assuming tomorrow equals today.
- **Uncertainty:** clear days are easy and cloudy days are hard, so the app shows a likely range for each day. It is meant to hold 80% of outcomes, and held 73% to 83% on data it was not fitted to.

- **Use at home:** an average household profile makes solar look better than it is, because real homes use power in bursts. With bursts added, the share of solar energy a home uses itself is within 5 percentage points of the mean of 11 measured Greek homes; without them it is up to 23 points off. Those homes were measured from April to September only.

There are no measurements from real panels in it yet: the comparison is with PVGIS and with satellite data.

## What is where

| Folder | Contents |
|---|---|
| `backend/` | API, solar model and PVGIS client (Python, FastAPI, pvlib) |
| `frontend/` | The page, installable as an app (TypeScript, Leaflet, Chart.js) |
| `analysis/` | Validation studies with their data and results |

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

No test needs the network. GitHub runs all of them after every push.

```sh
cd backend && .venv/bin/pytest
cd frontend && npm test        # logic
cd frontend && npm run e2e     # whole page, needs Google Chrome installed
```

The validation code has its own tests: `cd analysis && ../backend/.venv/bin/pytest`.

## Reproduce the studies

```sh
cd backend && .venv/bin/pip install -e '.[dev,analysis]' && cd ..
make studies
```

This recalculates every result in `analysis/results/` and draws the figures in `analysis/figures/` from the data in the repository, without the network. `make data` downloads the weather archives again; it only fetches files missing from `analysis/data/`.

## Deploy

The [Dockerfile](Dockerfile) builds one image with the page and the API, and includes PVGIS data for the listed cities. [render.yaml](render.yaml) describes the service for [Render](https://render.com)'s free plan.

```sh
docker build -t helios .
docker run -p 8000:8000 helios
```

## Data sources

Weather forecast: [Open-Meteo](https://open-meteo.com/), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), converted to solar output by Helios.

Solar radiation and PV reference data: [PVGIS](https://joint-research-centre.ec.europa.eu/photovoltaic-geographical-information-system-pvgis_en) © European Commission, Joint Research Centre.

Household electricity use: based on data from the [Agencia Estatal Boletín Oficial del Estado](https://www.boe.es) (profile P2.0TD for 2026, [BOE-A-2025-27012](https://www.boe.es/diario_boe/txt.php?id=BOE-A-2025-27012)). The bursts are measured in the [Plegma dataset](https://doi.org/10.15129/3b01a6c6-2efd-424a-b8b8-5fe7fa445ded) (Athanasoulias et al. 2024), using the daily profiles of [Gkolia et al.](https://doi.org/10.5281/zenodo.22231825), both [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); `analysis/data/greek_homes_2023.csv.gz` is that table rounded to whole watts.

Map: © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors. Building outlines: [OpenFreeMap](https://openfreemap.org/), [© OpenMapTiles](https://www.openmaptiles.org/), data from OpenStreetMap ([ODbL](https://opendatacommons.org/licenses/odbl/)).

## Licence

The code is under the [MIT licence](LICENSE). The weather, map and household data keep the terms of their sources, listed above.
