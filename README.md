<img src="frontend/public/icon.svg" width="64" height="64" alt="">

# Helios

What would solar panels make on your roof, and how much this week? Pick a place in the world, set the direction, tilt and size, and Helios shows:

- the energy per month and year, compared with the best possible roof at that spot,
- how long the system takes to pay for itself, with your own prices,
- the output for the next 7 days and the best hours to run heavy appliances.

It runs in the browser and can be installed on a phone. Every result lists the assumptions behind it, and yearly totals are checked against the European Commission's PVGIS calculator. The full design is in [SPEC.md](SPEC.md).

![The planner: roof description on the left, yearly yield and monthly chart on the right](assets/screenshot.png)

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

## Deploy

The [Dockerfile](Dockerfile) builds one image with the page and the API, and downloads PVGIS data for the listed cities. [render.yaml](render.yaml) describes the service for [Render](https://render.com)'s free plan.

```sh
docker build -t helios .
docker run -p 8000:8000 helios
```

## Data sources

Weather forecast: [Open-Meteo](https://open-meteo.com/), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), converted to solar output by Helios.

Solar radiation and PV reference data: [PVGIS](https://joint-research-centre.ec.europa.eu/photovoltaic-geographical-information-system-pvgis_en) © European Commission, Joint Research Centre.

Map: © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors.
