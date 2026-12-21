"""Small on-disk JSON cache for API responses."""

import hashlib
import json
import logging
import os
import tempfile
import time
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


class JsonCache:
    """One JSON file per request. Any disk problem counts as a miss, never as an error."""

    def __init__(self, directory: Path, max_age_s: float) -> None:
        self._directory = directory
        self._max_age_s = max_age_s

    def get(self, tool: str, params: dict[str, Any]) -> Any | None:
        path = self._path(tool, params)
        try:
            if time.time() - path.stat().st_mtime > self._max_age_s:
                return None
            return json.loads(path.read_text())
        except FileNotFoundError:
            return None
        except (OSError, ValueError) as error:
            logger.warning("Ignoring unreadable cache file %s: %s", path, error)
            return None

    def put(self, tool: str, params: dict[str, Any], value: Any) -> None:
        path = self._path(tool, params)
        try:
            self._directory.mkdir(parents=True, exist_ok=True)
            # Write to a temporary file first so a reader never sees half a file.
            handle, temp_name = tempfile.mkstemp(dir=self._directory, suffix=".tmp")
            with os.fdopen(handle, "w") as file:
                json.dump(value, file, separators=(",", ":"))
            os.replace(temp_name, path)
        except OSError as error:
            logger.warning("Could not write cache file %s: %s", path, error)

    def _path(self, tool: str, params: dict[str, Any]) -> Path:
        key = json.dumps([tool, params], sort_keys=True)
        digest = hashlib.sha256(key.encode()).hexdigest()[:24]
        return self._directory / f"{tool}-{digest}.json"
