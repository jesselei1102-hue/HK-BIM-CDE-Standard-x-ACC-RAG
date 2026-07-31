"""AECDM GraphQL client utilities.

AECDM (AEC Data Model) uses a GraphQL endpoint under APS.
For MVP we rely on existing 3LO/TokenProvider to provide a Bearer token.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import requests

from .token_provider import TokenProvider


DEFAULT_AECDM_GRAPHQL_URL = "https://developer.api.autodesk.com/aec/graphql"


class AecGraphQLError(RuntimeError):
    pass


@dataclass
class AECDMGraphqlClient:
    token_provider: TokenProvider
    graphql_url: str = DEFAULT_AECDM_GRAPHQL_URL
    timeout_seconds: float = 60.0

    def _headers(self) -> dict[str, str]:
        # Some APS endpoints accept either Authorization header or the token provider headers.
        # Keep both to be safe.
        headers = {
            "Authorization": f"Bearer {self.token_provider.get_valid_access_token()}",
            "Content-Type": "application/json",
            # AECDM GraphQL expects a GraphQL response accept header.
            # Using application/graphql-response+json avoids the 406 INVALID_ACCEPT_HEADER.
            "Accept": "application/graphql-response+json",
        }
        # Merge in any extra headers (region etc.) if provided by auth strategy.
        extra = self.token_provider.authorization_headers()
        # Do not let Data Management API Accept override GraphQL Accept.
        extra.pop("Accept", None)
        headers.update(extra)
        return headers

    def graphql(self, *, query: str, variables: dict[str, Any] | None = None) -> dict[str, Any]:
        payload: dict[str, Any] = {"query": query}
        if variables is not None:
            payload["variables"] = variables

        resp = requests.post(
            self.graphql_url,
            headers=self._headers(),
            json=payload,
            timeout=self.timeout_seconds,
        )
        if not resp.ok:
            raise AecGraphQLError(
                f"AECDM GraphQL request failed ({resp.status_code}): {resp.text[:500]}"
            )
        data = resp.json()
        if data.get("errors"):
            raise AecGraphQLError(f"AECDM GraphQL returned errors: {data['errors']!r}")
        # GraphQL responses typically contain a top-level `data` key.
        return data.get("data", {})

    def list_element_groups(self) -> list[dict[str, str]]:
        # Schema name might vary; we implement a tolerant parser.
        query = """
        query ListElementGroups {
          elementGroups {
            results {
              id
              name
            }
          }
        }
        """
        data = self.graphql(query=query)

        raw = data.get("elementGroups")
        if raw is None:
            # Fallback: some schemas might directly return an array.
            raw = data.get("elementGroup")

        if isinstance(raw, dict) and "results" in raw:
            groups = raw["results"]
        elif isinstance(raw, list):
            groups = raw
        else:
            groups = []

        out: list[dict[str, str]] = []
        for g in groups:
            if not isinstance(g, dict):
                continue
            gid = g.get("id") or g.get("elementGroupId")
            name = g.get("name") or ""
            if isinstance(gid, str) and gid:
                out.append({"id": str(gid), "name": str(name)})
        return out

    def elements_by_element_group(self, *, element_group_id: str, category: str) -> list[dict[str, Any]]:
        # This query mirrors the shape from BEP doc:
        # - filter by property.name.category == <category>
        # - return element id/name and its properties (name/value)
        query = """
        query GetElementsByElementGroup($elementGroupId: ID!, $category: String!) {
          elementsByElementGroup(
            elementGroupId: $elementGroupId
            filter: { query: "'property.name.category'=='%CATEGORY%'" }
          ) {
            results {
              id
              name
              properties {
                results {
                  name
                  value
                }
              }
            }
            pagination {
              cursor
            }
          }
        }
        """

        # The doc example hardcodes the filter query string; we substitute CATEGORY safely.
        # If the upstream schema supports a direct parameter, we can switch later.
        query = query.replace("%CATEGORY%", category.replace("'", "\\'"))

        variables = {"elementGroupId": element_group_id, "category": category}
        data = self.graphql(query=query, variables=variables)

        # tolerant parse for varying nesting
        root = data.get("elementsByElementGroup") or {}
        results = root.get("results") or []
        if isinstance(results, list):
            return results
        return []

    def elements_by_element_group_unfiltered(self, *, element_group_id: str) -> list[dict[str, Any]]:
        # Name-only probing: omit category filter and let downstream code decide
        # whether a required property exists.
        #
        # If the upstream schema rejects this query, callers should catch the exception
        # and fall back to the category-filtered method.
        query = """
        query GetElementsByElementGroup($elementGroupId: ID!) {
          elementsByElementGroup(
            elementGroupId: $elementGroupId
          ) {
            results {
              id
              name
              properties {
                results {
                  name
                  value
                }
              }
            }
            pagination {
              cursor
            }
          }
        }
        """

        variables = {"elementGroupId": element_group_id}
        data = self.graphql(query=query, variables=variables)
        root = data.get("elementsByElementGroup") or {}
        results = root.get("results") or []
        if isinstance(results, list):
            return results
        return []

