"""Download the weather archives for the forecast study into analysis/data (CC BY 4.0).

    backend/.venv/bin/python analysis/download.py [city ...]

Small requests, one at a time: the archives are slow and refuse parallel use. Every answer
is kept in analysis/.cache, so an interrupted download continues where it stopped.
"""

import json
import sys
import time
from pathlib import Path

import httpx
import pandas as pd

from sites import SITES, STUDY_END, STUDY_START, Site

HERE = Path(__file__).parent
RAW = HERE / ".cache"
DATA = HERE / "data"

LEADS = range(1, 8)  # days ahead
RADIATION = {
    "shortwave_radiation": "ghi",
    "direct_normal_irradiance": "dni",
    "diffuse_radiation": "dhi",
}
SURFACE = {"temperature_2m": "temp_air", "wind_speed_10m": "wind_speed"}
WEATHER = RADIATION | SURFACE

SOURCES = {
    "forecast": {
        "url": "https://previous-runs-api.open-meteo.com/v1/forecast",
        # The value predicted N x 24 hours before the hour it is for.
        "columns": {
            f"{name}_previous_day{lead}": f"{short}_{lead}"
            for lead in LEADS
            for name, short in WEATHER.items()
        },
        "params": {},
    },
    "satellite": {
        "url": "https://satellite-api.open-meteo.com/v1/archive",
        "columns": RADIATION,
        "params": {"models": "eumetsat_sarah3"},
    },
    "surface": {
        "url": "https://archive-api.open-meteo.com/v1/archive",
        "columns": SURFACE,
        "params": {},
    },
}
CHUNK_DAYS = 28
PAUSE_S = 1
# Asking again too soon keeps the archive's limit in force, so the waits get longer.
BUSY_WAITS_S = (60, 300, 600, 900)


def main(names: list[str]) -> None:
    with httpx.Client(timeout=120) as http:
        for site in [site for site in SITES if not names or site.name in names]:
            for kind in ("satellite", "surface", "forecast"):
                target = DATA / f"{site.name.lower()}_{kind}.csv.gz"
                if target.exists():
                    continue
                download(http, site, kind).to_csv(
                    target, compression={"method": "gzip", "mtime": 0}
                )
                print(f"{target.name}: done", flush=True)


def download(http: httpx.Client, site: Site, kind: str) -> pd.DataFrame:
    source = SOURCES[kind]
    parts = []
    for start in pd.date_range(STUDY_START, STUDY_END, freq=f"{CHUNK_DAYS}D"):
        end = min(start + pd.Timedelta(days=CHUNK_DAYS - 1), pd.Timestamp(STUDY_END))
        params = {
            "latitude": site.latitude,
            "longitude": site.longitude,
            "hourly": ",".join(source["columns"]),
            "start_date": f"{start:%Y-%m-%d}",
            "end_date": f"{end:%Y-%m-%d}",
            "timezone": "GMT",
            "wind_speed_unit": "ms",
            **source["params"],
        }
        raw = RAW / f"{site.name.lower()}_{kind}_{start:%Y%m%d}_{CHUNK_DAYS}.json"
        parts.append(_table(fetch(http, source["url"], params, raw), source["columns"]))
    return pd.concat(parts)


def fetch(http: httpx.Client, url: str, params: dict, raw: Path) -> dict:
    if raw.exists():
        return json.loads(raw.read_text())
    for wait in BUSY_WAITS_S:
        began = time.monotonic()
        try:
            response = http.get(url, params=params)
        except httpx.TransportError as error:
            problem = type(error).__name__
        else:
            if response.is_success:
                RAW.mkdir(exist_ok=True)
                raw.write_text(response.text)
                print(f"{raw.name}: {time.monotonic() - began:.1f} s", flush=True)
                time.sleep(PAUSE_S)
                return response.json()
            problem = f"{response.status_code} {response.text[:100]}"
            if response.status_code not in (429, 500, 502, 503, 504):
                raise SystemExit(f"{raw.name}: {problem}")
        print(f"{raw.name}: {problem}, waiting {wait} s", flush=True)
        time.sleep(wait)
    raise SystemExit(f"{raw.name}: gave up, run again later to continue")


def _table(body: dict, columns: dict[str, str]) -> pd.DataFrame:
    hourly = body["hourly"]
    index = pd.DatetimeIndex(pd.to_datetime(hourly["time"], utc=True), name="time")
    return pd.DataFrame({short: hourly[name] for name, short in columns.items()}, index=index)


if __name__ == "__main__":
    main(sys.argv[1:])
