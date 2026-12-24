"""The app must show the ranges that the study measured."""

import pytest

from app.config import FORECAST_RANGES
from style import load_results


def test_app_uses_the_measured_ranges():
    measured = load_results("forecast")["ranges"]

    assert set(measured) == {str(lead) for lead in FORECAST_RANGES}
    for lead, ranges in FORECAST_RANGES.items():
        for name, limits in ranges.items():
            assert limits == pytest.approx(measured[str(lead)][name], abs=0.0051)
