from __future__ import annotations

import json
import stat
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

from acc_ops.auth import (
    ApsAuthConfig,
    ApsAuthError,
    ApsThreeLeggedAuth,
    TokenStore,
    create_pkce_pair,
)


def _config(tmp_path: Path) -> ApsAuthConfig:
    return ApsAuthConfig(
        client_id="client-id",
        callback_url="http://localhost:5001/",
        token_path=tmp_path / "tokens.json",
    )


def test_config_rejects_non_local_callback(tmp_path: Path) -> None:
    config = ApsAuthConfig(
        client_id="client-id",
        callback_url="https://example.com/callback",
        token_path=tmp_path / "tokens.json",
    )

    with pytest.raises(ApsAuthError, match="local"):
        config.validate()


def test_authorization_url_uses_state_scopes_and_pkce(tmp_path: Path) -> None:
    config = _config(tmp_path)
    auth = ApsThreeLeggedAuth(config)
    verifier, challenge = create_pkce_pair()

    url = auth.build_authorization_url(state="state-value", code_challenge=challenge)
    query = parse_qs(urlparse(url).query)

    assert len(verifier) >= 43
    assert query["client_id"] == ["client-id"]
    assert query["state"] == ["state-value"]
    assert query["scope"] == ["data:read data:create"]
    assert query["code_challenge"] == [challenge]
    assert "client_secret" not in url


def test_token_store_uses_owner_only_permissions(tmp_path: Path) -> None:
    path = tmp_path / "auth" / "tokens.json"
    store = TokenStore(path)
    token = {
        "access_token": "secret-access-token",
        "refresh_token": "secret-refresh-token",
        "expires_at": 1234,
    }

    store.save(token)

    assert store.load() == token
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700


def test_status_never_returns_token_values(tmp_path: Path) -> None:
    config = _config(tmp_path)
    auth = ApsThreeLeggedAuth(config)
    auth.store.save(
        {
            "access_token": "secret-access-token",
            "refresh_token": "secret-refresh-token",
            "expires_at": 4_102_444_800,
            "scope": "data:read data:create",
        }
    )

    payload = json.dumps(auth.status())

    assert "secret-access-token" not in payload
    assert "secret-refresh-token" not in payload
    assert auth.status()["authenticated"] is True
    assert auth.status()["has_refresh_token"] is True


def test_pkce_token_exchange_uses_client_id_without_secret(tmp_path: Path) -> None:
    class FakeResponse:
        ok = True
        status_code = 200
        text = ""

        @staticmethod
        def json() -> dict:
            return {
                "access_token": "access",
                "refresh_token": "refresh",
                "expires_in": 3600,
            }

    class FakeSession:
        def __init__(self) -> None:
            self.request: dict | None = None

        def post(self, url: str, **kwargs: object) -> FakeResponse:
            self.request = {"url": url, **kwargs}
            return FakeResponse()

    session = FakeSession()
    auth = ApsThreeLeggedAuth(_config(tmp_path), session=session)  # type: ignore[arg-type]

    auth.exchange_code(code="authorization-code", code_verifier="verifier")

    assert session.request is not None
    assert "auth" not in session.request
    data = session.request["data"]
    assert isinstance(data, dict)
    assert data["client_id"] == "client-id"
    assert "client_secret" not in data
    assert data["code_verifier"] == "verifier"
