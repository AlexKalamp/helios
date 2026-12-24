"""Error measures for the forecast study. Pure functions."""

import numpy as np
import pandas as pd


def scores(forecast: pd.Series, observed: pd.Series) -> dict[str, float]:
    """MAE, RMSE and bias, in the unit of the inputs. Positive bias: forecast too high."""
    if not forecast.index.equals(observed.index):
        raise ValueError("Forecast and observation are for different days")
    error = forecast - observed
    if error.isna().any():
        raise ValueError("Missing values")
    return {
        "mae": float(error.abs().mean()),
        "rmse": float(np.sqrt((error**2).mean())),
        "bias": float(error.mean()),
        "mean_observed": float(observed.mean()),
        "days": len(error),
    }


def range_quantiles(
    forecast: pd.Series, observed: pd.Series, group: pd.Series, coverage: float
) -> dict[str, tuple[float, float]]:
    """Per group, the factors on the forecast between which the given share of days fell."""
    tail = (1 - coverage) / 2
    ratio = (observed / forecast).groupby(group)
    low, high = ratio.quantile(tail), ratio.quantile(1 - tail)
    return {name: (float(low[name]), float(high[name])) for name in low.index}


def range_score(
    forecast: pd.Series,
    observed: pd.Series,
    group: pd.Series,
    ranges: dict[str, tuple[float, float]],
) -> float:
    """Share of days on which the observation fell inside the range."""
    low = forecast * group.map(lambda name: ranges[name][0])
    high = forecast * group.map(lambda name: ranges[name][1])
    return float(((observed >= low) & (observed <= high)).mean())


def skill_interval(
    forecast: pd.Series, naive: pd.Series, observed: pd.Series, block: int, draws: int = 2000
) -> tuple[float, float]:
    """95 % interval of the skill (1 - MAE / naive MAE), by resampling whole blocks of days.

    Blocks, because the weather of neighbouring days is related.
    """
    errors = np.column_stack([(forecast - observed).abs(), (naive - observed).abs()])
    starts = np.arange(len(errors) - block + 1)
    chosen = np.random.default_rng(0).choice(starts, size=(draws, len(errors) // block))
    days = (chosen[:, :, None] + np.arange(block)).reshape(draws, -1)
    means = errors[days].mean(axis=1)
    low, high = np.quantile(1 - means[:, 0] / means[:, 1], [0.025, 0.975])
    return float(low), float(high)
