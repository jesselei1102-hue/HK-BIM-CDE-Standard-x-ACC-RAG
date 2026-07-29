"""APS Data Management endpoint rate limiting."""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from threading import Lock
from typing import Callable

# Per-endpoint limits from APS DM rate limits documentation.
ENDPOINT_LIMITS_PER_MINUTE: dict[str, int] = {
    "GET /project/v1/hubs": 50,
    "GET /project/v1/hubs/{hub_id}": 50,
    "GET /project/v1/hubs/{hub_id}/projects": 50,
    "GET /project/v1/hubs/{hub_id}/projects/{project_id}/topFolders": 300,
    "GET /data/v1/projects/{project_id}/folders/{folder_id}/contents": 300,
    "POST /data/v1/projects/{project_id}/folders": 50,
}

DEFAULT_LIMIT_PER_MINUTE = 50


def normalize_path(path: str) -> str:
    normalized = path.split("?", 1)[0]
    if normalized.startswith("https://developer.api.autodesk.com"):
        normalized = normalized.removeprefix("https://developer.api.autodesk.com")
    normalized = re.sub(r"/b\.[0-9a-fA-F-]+", "/{hub_id}", normalized)
    normalized = re.sub(r"/projects/b\.[0-9a-fA-F-]+", "/projects/{project_id}", normalized)
    normalized = re.sub(r"/folders/[^/]+", "/folders/{folder_id}", normalized)
    return normalized


def endpoint_key(method: str, path: str) -> str:
    normalized = normalize_path(path)
    key = f"{method.upper()} {normalized}"
    if key in ENDPOINT_LIMITS_PER_MINUTE:
        return key
    for pattern, _limit in ENDPOINT_LIMITS_PER_MINUTE.items():
        regex = "^" + re.escape(pattern).replace(r"\{hub_id\}", r"[^/]+")
        regex = regex.replace(r"\{project_id\}", r"[^/]+")
        regex = regex.replace(r"\{folder_id\}", r"[^/]+") + "$"
        if re.match(regex, key):
            return pattern
    return key


@dataclass
class RateLimiter:
    """Simple per-endpoint spacing limiter with a small safety margin."""

    limits_per_minute: dict[str, int] = field(
        default_factory=lambda: dict(ENDPOINT_LIMITS_PER_MINUTE)
    )
    safety_factor: float = 0.9
    _last_request_at: dict[str, float] = field(default_factory=dict)
    _lock: Lock = field(default_factory=Lock)

    def wait_for(self, method: str, path: str) -> None:
        key = endpoint_key(method, path)
        limit = self.limits_per_minute.get(key, DEFAULT_LIMIT_PER_MINUTE)
        effective_limit = max(1, int(limit * self.safety_factor))
        min_interval = 60.0 / effective_limit
        with self._lock:
            now = time.monotonic()
            last = self._last_request_at.get(key, 0.0)
            delay = min_interval - (now - last)
            if delay > 0:
                time.sleep(delay)
            self._last_request_at[key] = time.monotonic()


def retry_after_seconds(headers: dict[str, str], *, default: int = 5) -> int:
    raw = headers.get("Retry-After") or headers.get("retry-after") or str(default)
    try:
        return max(1, int(float(raw)))
    except ValueError:
        return default


def sleep_from_retry_after(
    headers: dict[str, str],
    *,
    sleep: Callable[[float], None] = time.sleep,
    default: int = 5,
) -> None:
    sleep(float(retry_after_seconds(headers, default=default)))
