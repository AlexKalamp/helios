"""Command-line demo: our annual and monthly yield next to PVGIS's own estimate.

Usage (from backend/): .venv/bin/python -m app.demo --lat 35.34 --lon 25.13 --kwp 5
"""

import argparse
import calendar
import sys
from collections.abc import Sequence

from app.config import ASSUMPTIONS
from app.model.simulate import annual_yield, simulate
from app.model.system import PVSystem
from app.sources.fetch import SourceError
from app.sources.pvgis import PvgisClient


def main(argv: Sequence[str] | None = None, client: PvgisClient | None = None) -> int:
    parser = argparse.ArgumentParser(description="Estimate the yearly output of a PV system.")
    parser.add_argument("--lat", type=float, default=35.34, help="latitude (default: Heraklion)")
    parser.add_argument("--lon", type=float, default=25.13, help="longitude")
    parser.add_argument("--tilt", type=float, default=30, help="degrees from horizontal")
    parser.add_argument("--azimuth", type=float, default=180, help="degrees, 180 = south")
    parser.add_argument("--kwp", type=float, default=5, help="system size in kWp")
    args = parser.parse_args(argv)
    try:
        system = PVSystem(args.lat, args.lon, args.tilt, args.azimuth, args.kwp)
    except ValueError as error:
        parser.error(str(error))

    client = client or PvgisClient()
    try:
        year = client.tmy(system.latitude, system.longitude)
        pvgis = client.pvcalc(system)
    except SourceError as error:
        print(error, file=sys.stderr)
        return 1

    ours = annual_yield(simulate(system, year.weather, year.time_offset)["ac_kw"], system.kwp)
    rows = [
        (calendar.month_abbr[number], mine, theirs)
        for number, (mine, theirs) in enumerate(
            zip(ours.monthly_kwh, pvgis.monthly_kwh, strict=True), start=1
        )
    ]
    rows.append(("Year", ours.annual_kwh, pvgis.annual_kwh))

    print(f"{'kWh':<6}{'Helios':>8}{'PVGIS':>8}{'diff':>8}")
    for name, mine, theirs in rows:
        difference = f"{100 * (mine / theirs - 1):+.1f}%" if theirs else "n/a"
        print(f"{name:<6}{mine:>8,.0f}{theirs:>8,.0f}{difference:>8}")
    print(f"\nSpecific yield: {ours.specific_yield:,.0f} kWh/kWp per year")
    print(f"Typical year-to-year spread (PVGIS): ±{pvgis.annual_sd_kwh:,.0f} kWh")
    print(f"Weather: {year.radiation_db}, {year.year_min}-{year.year_max}")
    print("\nAssumptions")
    for item in ASSUMPTIONS.values():
        print(f"  {item.label}: {item.value:g} {item.unit} [{item.source}]")
    return 0


if __name__ == "__main__":
    sys.exit(main())
