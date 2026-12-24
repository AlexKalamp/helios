"""The household profile in the app must be the one the study produces."""

import numpy as np
import pytest

from app.sources.household import load_profile
from study_household import average_profile, household_profile
from style import load_results


def test_the_app_uses_the_profile_from_the_study():
    result = load_results("household")
    profile = household_profile(result["daily_spread"], result["hourly_spread"])

    assert load_profile() == pytest.approx(profile, rel=1e-5)


def test_bursts_do_not_change_the_seasons():
    january = slice(0, 31 * 24)
    assert load_profile()[january].sum() == pytest.approx(average_profile()[january].sum())


def test_with_bursts_the_model_is_close_to_the_homes():
    result = load_results("household")
    measured = np.array(result["measured"])

    # The figure given in the README.
    assert np.abs(np.array(result["app_profile"]) - measured).max() < 0.05
    assert max(result["held_out_errors"]) < 0.05
    assert np.abs(np.array(result["average_profile"]) - measured).max() > 0.1
