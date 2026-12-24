"""Keeps API answers in the repository as compressed cache files."""

import gzip
from pathlib import Path


def pack(cache: Path, target: Path) -> None:
    """Compress every PVGIS answer in the cache. Same input, same bytes, so git stays quiet."""
    target.mkdir(parents=True, exist_ok=True)
    for path in sorted([*cache.glob("tmy-*.json"), *cache.glob("PVcalc-*.json")]):
        (target / f"{path.name}.gz").write_bytes(gzip.compress(path.read_bytes(), 9, mtime=0))


def unpack(source: Path, cache: Path) -> None:
    """Put the kept answers in the cache, except those it already has."""
    cache.mkdir(parents=True, exist_ok=True)
    for path in source.glob("*.json.gz"):
        target = cache / path.name.removesuffix(".gz")
        if not target.exists():
            target.write_bytes(gzip.decompress(path.read_bytes()))
