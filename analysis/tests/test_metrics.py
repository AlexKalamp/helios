import numpy as np
import pandas as pd
import pytest

from metrics import range_quantiles, range_score, scores, skill_interval


def test_scores_by_hand():
    result = scores(pd.Series([3.0, 1.0, 5.0]), pd.Series([1.0, 1.0, 4.0]))

    assert result["mae"] == pytest.approx(1.0)
    assert result["rmse"] == pytest.approx(np.sqrt(5 / 3))
    assert result["bias"] == pytest.approx(1.0)  # forecast too high counts as positive
    assert result["mean_observed"] == pytest.approx(2.0)
    assert result["days"] == 3


def test_scores_refuse_gaps_and_misaligned_days():
    with pytest.raises(ValueError):
        scores(pd.Series([1.0, np.nan]), pd.Series([1.0, 1.0]))
    with pytest.raises(ValueError):
        scores(pd.Series([1.0], index=[0]), pd.Series([1.0], index=[1]))


def test_range_quantiles_per_group():
    forecast = pd.Series([10.0] * 22)
    observed = pd.Series([*np.linspace(5, 15, 11), *np.linspace(9, 11, 11)])
    group = pd.Series(["cloudy"] * 11 + ["clear"] * 11)

    ranges = range_quantiles(forecast, observed, group, 0.8)

    assert ranges["cloudy"] == pytest.approx((0.6, 1.4))
    assert ranges["clear"] == pytest.approx((0.92, 1.08))


def test_range_score_counts_days_inside():
    forecast = pd.Series([10.0, 10.0, 10.0, 10.0])
    observed = pd.Series([8.0, 10.0, 12.0, 13.0])
    group = pd.Series(["a"] * 4)

    assert range_score(forecast, observed, group, {"a": (0.8, 1.2)}) == pytest.approx(0.75)


def test_skill_interval_brackets_the_skill():
    random = np.random.default_rng(1)
    observed = pd.Series(random.normal(5, 1, 700))
    forecast = observed + random.normal(0, 0.5, 700)
    naive = observed + random.normal(0, 1.0, 700)

    low, high = skill_interval(forecast, naive, observed, block=7)

    assert low < 0.5 < high
    assert high - low < 0.15


def test_skill_interval_is_repeatable():
    observed = pd.Series(np.arange(70.0))

    args = (observed + 1, observed + np.tile([1.0, 3.0], 35), observed)
    assert skill_interval(*args, block=7) == skill_interval(*args, block=7)
