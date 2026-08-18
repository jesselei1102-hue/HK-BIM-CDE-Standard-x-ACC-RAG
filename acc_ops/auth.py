"""Autodesk APS three-legged OAuth for local agent workflows."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import stat
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlencode, urlparse

import requests
from dotenv import load_dotenv


APS_AUTH_URL = "https://developer.api.autodesk.com/authentication/v2/authorize"
APS_TOKEN_URL = "https://developer.api.autodesk.com/authentication/v2/token"
DEFAULT_SCOPES = ("data:read", "data:create")


class ApsAuthError(RuntimeError):
    """Raised when APS authentication cannot complete safely."""


@dataclass(frozen=True)
class ApsAuthConfig:
    client_id: str
    callback_url: str
    scopes: tuple[str, ...] = DEFAULT_SCOPES
    token_path: Path = Path(".aps_auth/tokens.json")
    timeout_seconds: float = 30.0

    @classmethod
    def from_env(cls) -> "ApsAuthConfig":
        load_dotenv()
        missing = [
            name
            for name in ("APS_CLIENT_ID", "APS_CALLBACK_URL")
            if not os.getenv(name)
        ]
        if missing:
            raise ApsAuthError(
                "Missing required environment variables: " + ", ".join(missing)
            )

        scopes = tuple(
            scope
            for scope in os.getenv("APS_SCOPES", " ".join(DEFAULT_SCOPES)).split()
            if scope
        )
        token_path = Path(
            os.getenv("APS_TOKEN_PATH", ".aps_auth/tokens.json")
        ).expanduser()
        config = cls(
            client_id=os.environ["APS_CLIENT_ID"],
            callback_url=os.environ["APS_CALLBACK_URL"],
            scopes=scopes,
            token_path=token_path,
            timeout_seconds=float(os.getenv("APS_HTTP_TIMEOUT", "30")),
        )
        config.validate()
        return config

    def validate(self) -> None:
        callback = urlparse(self.callback_url)
        if callback.scheme != "http":
            raise ApsAuthError(
                "Local APS_CALLBACK_URL must use http://localhost or http://127.0.0.1"
            )
        if callback.hostname not in {"localhost", "127.0.0.1", "::1"}:
            raise ApsAuthError("APS_CALLBACK_URL must point to the local machine")
        if callback.port is None:
            raise ApsAuthError("APS_CALLBACK_URL must include an explicit port")
        if not self.scopes:
            raise ApsAuthError("APS_SCOPES cannot be empty")


class TokenStore:
    """Stores OAuth tokens locally with owner-only permissions."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def load(self) -> dict[str, Any] | None:
        if not self.path.is_file():
            return None
        return json.loads(self.path.read_text(encoding="utf-8"))

    def save(self, token: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(self.path.parent, 0o700)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(
            json.dumps(token, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        os.chmod(temporary, stat.S_IRUSR | stat.S_IWUSR)
        temporary.replace(self.path)
        os.chmod(self.path, stat.S_IRUSR | stat.S_IWUSR)

    def delete(self) -> bool:
        if not self.path.exists():
            return False
        self.path.unlink()
        return True


def _base64url(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def create_pkce_pair() -> tuple[str, str]:
    verifier = _base64url(secrets.token_bytes(48))
    challenge = _base64url(hashlib.sha256(verifier.encode("ascii")).digest())
    return verifier, challenge


class ApsThreeLeggedAuth:
    def __init__(
        self,
        config: ApsAuthConfig,
        *,
        session: requests.Session | None = None,
    ) -> None:
        self.config = config
        self.store = TokenStore(config.token_path)
        self.session = session or requests.Session()

    def build_authorization_url(
        self,
        *,
        state: str,
        code_challenge: str,
    ) -> str:
        query = urlencode(
            {
                "response_type": "code",
                "client_id": self.config.client_id,
                "redirect_uri": self.config.callback_url,
                "scope": " ".join(self.config.scopes),
                "state": state,
                "code_challenge": code_challenge,
                "code_challenge_method": "S256",
            }
        )
        return f"{APS_AUTH_URL}?{query}"

    def exchange_code(self, *, code: str, code_verifier: str) -> dict[str, Any]:
        response = self.session.post(
            APS_TOKEN_URL,
            data={
                "grant_type": "authorization_code",
                "client_id": self.config.client_id,
                "code": code,
                "redirect_uri": self.config.callback_url,
                "code_verifier": code_verifier,
            },
            timeout=self.config.timeout_seconds,
        )
        token = self._parse_token_response(response, operation="code exchange")
        self.store.save(token)
        return token

    def refresh(self, refresh_token: str) -> dict[str, Any]:
        response = self.session.post(
            APS_TOKEN_URL,
            data={
                "grant_type": "refresh_token",
                "client_id": self.config.client_id,
                "refresh_token": refresh_token,
                "scope": " ".join(self.config.scopes),
            },
            timeout=self.config.timeout_seconds,
        )
        token = self._parse_token_response(response, operation="token refresh")
        if "refresh_token" not in token:
            token["refresh_token"] = refresh_token
        self.store.save(token)
        return token

    def get_valid_access_token(self) -> str:
        token = self.store.load()
        if not token:
            raise ApsAuthError("Not authenticated. Run the login command first.")
        if time.time() < float(token.get("expires_at", 0)) - 60:
            return str(token["access_token"])
        refresh_token = token.get("refresh_token")
        if not refresh_token:
            raise ApsAuthError(
                "Access token expired and no refresh token is available. Log in again."
            )
        refreshed = self.refresh(str(refresh_token))
        return str(refreshed["access_token"])

    @staticmethod
    def _parse_token_response(
        response: requests.Response,
        *,
        operation: str,
    ) -> dict[str, Any]:
        if not response.ok:
            detail = response.text[:500]
            raise ApsAuthError(
                f"APS {operation} failed ({response.status_code}): {detail}"
            )
        data = response.json()
        if "access_token" not in data:
            raise ApsAuthError(f"APS {operation} returned no access_token")
        data["expires_at"] = time.time() + float(data.get("expires_in", 3600))
        return data

    def authorization_headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.get_valid_access_token()}",
            "Accept": "application/vnd.api+json",
        }

    def status(self) -> dict[str, Any]:
        token = self.store.load()
        if not token:
            return {"authenticated": False, "token_path": str(self.store.path)}
        expires_at = float(token.get("expires_at", 0))
        return {
            "authenticated": True,
            "expired": time.time() >= expires_at,
            "expires_at": expires_at,
            "has_refresh_token": bool(token.get("refresh_token")),
            "scope": token.get("scope", " ".join(self.config.scopes)),
            "token_path": str(self.store.path),
        }
