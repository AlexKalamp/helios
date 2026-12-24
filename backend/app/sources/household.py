"""Reads the household profile kept in the repository; analysis/study_household.py makes it."""

import gzip
from functools import cache

import numpy as np

from app import config


@cache
def load_profile() -> np.ndarray:
    """Share of the year's use in each UTC hour of a year without 29 February."""
    with gzip.open(config.HOUSEHOLD_PROFILE, "rt") as file:
        profile = np.array([float(line) for line in file])
    profile.flags.writeable = False  # shared by all requests
    return profile
