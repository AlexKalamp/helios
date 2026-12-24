"""Shared by the weather clients: polite retries and one set of errors."""

import time
from collections.abc import Callable
from typing import Any

import httpx

from app import config

RETRY_STATUSES = {429, 500, 502, 503, 504, 529}


class SourceError(Exception):
    """Base class for all problems with an outside data source."""


class RequestRejectedError(SourceError):
    """The source rejected the request; the message says why."""


class NoDataHereError(RequestRejectedError):
    """The source has no data for this place, e.g. a point in the sea."""


class SourceUnavailableError(SourceError):
    """The source is down, overloaded or not answering properly. Trying later may work."""


def get_with_retries(
    http: httpx.Client,
    url: str,
    params: dict[str, Any],
    source: str,
    sleep: Callable[[float], None] = time.sleep,
) -> httpx.Response:
    """The response, successful or rejected. Temporary failures are retried, then raised."""
    problem = ""
    for delay in (*config.RETRY_DELAYS_S, None):
        try:
            response = http.get(url, params=params)
        except httpx.TransportError as error:
            problem = type(error).__name__
        else:
            # The APIs never redirect; PVGIS does so to a notice page during maintenance.
            if response.status_code not in RETRY_STATUSES and not response.is_redirect:
                return response
            problem = f"HTTP {response.status_code}"
        if delay is not None:
            sleep(delay)
    raise SourceUnavailableError(f"{source} is not available right now ({problem})")
