import os
import time

import pytest

from app.sources.cache import JsonCache


@pytest.fixture
def cache(tmp_path):
    return JsonCache(tmp_path / "cache", max_age_s=3600)


def test_returns_none_when_nothing_is_stored(cache):
    assert cache.get("tmy", {"lat": 35.34}) is None


def test_returns_what_was_stored(cache):
    cache.put("tmy", {"lat": 35.34}, {"answer": 42})

    assert cache.get("tmy", {"lat": 35.34}) == {"answer": 42}


def test_different_params_do_not_collide(cache):
    cache.put("tmy", {"lat": 35.34}, "heraklion")
    cache.put("PVcalc", {"lat": 35.34}, "pvcalc")

    assert cache.get("tmy", {"lat": 37.98}) is None
    assert cache.get("tmy", {"lat": 35.34}) == "heraklion"


def test_param_order_does_not_matter(cache):
    cache.put("tmy", {"lat": 1, "lon": 2}, "value")

    assert cache.get("tmy", {"lon": 2, "lat": 1}) == "value"


def test_old_entries_expire(cache, tmp_path):
    cache.put("tmy", {"lat": 35.34}, "old")
    (path,) = (tmp_path / "cache").glob("*.json")
    two_hours_ago = time.time() - 7200
    os.utime(path, (two_hours_ago, two_hours_ago))

    assert cache.get("tmy", {"lat": 35.34}) is None


def test_corrupt_file_counts_as_a_miss(cache, tmp_path):
    cache.put("tmy", {"lat": 35.34}, "value")
    (path,) = (tmp_path / "cache").glob("*.json")
    path.write_text('{"half a fi')

    assert cache.get("tmy", {"lat": 35.34}) is None


def test_unwritable_location_does_not_break_the_request(tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("")

    JsonCache(blocker / "cache", max_age_s=3600).put("tmy", {"lat": 35.34}, "value")
