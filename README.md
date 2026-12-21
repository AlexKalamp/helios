<img src="assets/icon.svg" width="64" height="64" alt="">

# Helios

Created in [T3 Code](https://t3.codes).

A solar planner and 7-day PV forecast for rooftop systems. **Work in progress:** the PV model and the PVGIS client are ready; the web app is next. The full design is in [SPEC.md](SPEC.md).

## Run it locally

Needs Python 3.11 or newer.

```sh
cd backend
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'
.venv/bin/pytest                  # tests, no network needed
.venv/bin/python -m app.demo      # yearly yield next to PVGIS's estimate
.venv/bin/python -m app.demo --lat 37.98 --lon 23.73 --tilt 25 --azimuth 200 --kwp 4
```

## Data sources

Solar radiation and PV reference data: [PVGIS](https://joint-research-centre.ec.europa.eu/photovoltaic-geographical-information-system-pvgis_en) © European Commission, Joint Research Centre.
