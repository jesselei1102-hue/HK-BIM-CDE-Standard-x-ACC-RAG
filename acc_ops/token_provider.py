"""Authentication token provider interfaces.

This repo currently authenticates with APS OAuth (3-legged, 3LO).
We add a small abstraction so future auth strategies (e.g. SSA) can plug in
without rewriting all feature scripts.
"""

from __future__ import annotations

from typing import Protocol


class TokenProvider(Protocol):
    """Provides a valid access token for downstream APIs."""

    def get_valid_access_token(self) -> str: ...

    def authorization_headers(self) -> dict[str, str]: ...


class NotImplementedTokenProvider(RuntimeError):
    """Raised when an auth strategy is referenced but not implemented."""

