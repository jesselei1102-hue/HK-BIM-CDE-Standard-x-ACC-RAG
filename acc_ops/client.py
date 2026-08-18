"""APS Data Management HTTP client."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

import requests

from acc_ops.auth import ApsThreeLeggedAuth
from acc_ops.rate_limit import RateLimiter, retry_after_seconds

APS_BASE_URL = "https://developer.api.autodesk.com"
MAX_RATE_LIMIT_RETRIES = 5


class ApsClientError(RuntimeError):
    """Raised when an APS Data Management request fails."""


@dataclass
class ApsDataClient:
    auth: ApsThreeLeggedAuth
    region: str | None = None
    rate_limiter: RateLimiter = field(default_factory=RateLimiter)

    def set_region(self, region: str) -> None:
        if region not in {"US", "EMEA"}:
            raise ApsClientError(f"Unsupported APS region: {region}")
        self.region = region

    def request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        expected_status: int | tuple[int, ...] = 200,
    ) -> dict[str, Any]:
        url = path if path.startswith("http") else f"{APS_BASE_URL}{path}"
        expected = (expected_status,) if isinstance(expected_status, int) else expected_status

        for attempt in range(MAX_RATE_LIMIT_RETRIES + 1):
            self.rate_limiter.wait_for(method, path)
            headers = self.auth.authorization_headers()
            if self.region:
                headers["x-ads-region"] = self.region
            if json_body is not None:
                headers["Content-Type"] = "application/vnd.api+json"

            response = self.auth.session.request(
                method,
                url,
                headers=headers,
                params=params,
                json=json_body,
                timeout=self.auth.config.timeout_seconds,
            )

            if response.status_code == 429 and attempt < MAX_RATE_LIMIT_RETRIES:
                time.sleep(retry_after_seconds(dict(response.headers)))
                continue

            if response.status_code not in expected:
                raise ApsClientError(
                    f"APS {method} {path} failed ({response.status_code}): "
                    f"{response.text[:500]}"
                )
            if response.status_code == 204 or not response.content:
                return {}
            return response.json()

        raise ApsClientError(f"APS {method} {path} exceeded rate-limit retries")

    def get_json(
        self,
        path: str,
        *,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        return self.request("GET", path, params=params)

    def post_json(
        self,
        path: str,
        body: dict[str, Any],
        *,
        expected_status: int | tuple[int, ...] = 201,
    ) -> dict[str, Any]:
        return self.request("POST", path, json_body=body, expected_status=expected_status)

    def paginate(
        self,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        page_limit: int = 200,
    ) -> list[dict[str, Any]]:
        collected: list[dict[str, Any]] = []
        page_number = 0
        base_params = dict(params or {})

        while True:
            query = {
                **base_params,
                "page[limit]": page_limit,
                "page[number]": page_number,
            }
            payload = self.get_json(path, params=query)
            collected.extend(payload.get("data", []))
            links = payload.get("links", {})
            if not links.get("next"):
                break
            page_number += 1

        return collected


def hub_region(hub: dict[str, Any]) -> str:
    attributes = hub.get("attributes", {})
    region = attributes.get("region")
    if region:
        return str(region)
    extension = attributes.get("extension", {})
    data = extension.get("data", {}) if isinstance(extension, dict) else {}
    region = data.get("region") if isinstance(data, dict) else None
    if region:
        return str(region)
    raise ApsClientError(
        f"Hub {hub.get('id', '(unknown)')} has no region attribute"
    )


def resource_name(resource: dict[str, Any]) -> str:
    attributes = resource.get("attributes", {})
    for key in ("displayName", "name"):
        value = attributes.get(key)
        if isinstance(value, str) and value:
            return value
    return ""


def matches_query(name: str, query: str) -> bool:
    return query.casefold() in name.casefold()


def encode_folder_id(folder_id: str) -> str:
    return requests.utils.quote(folder_id, safe="")
