#!/usr/bin/env python3
"""Local APS 3LO login and connection checks.

Examples:
    python scripts/aps_auth_3lo.py login
    python scripts/aps_auth_3lo.py status
    python scripts/aps_auth_3lo.py check
    python scripts/aps_auth_3lo.py logout
"""

from __future__ import annotations

import argparse
import json
import secrets
import sys
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import requests

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from acc_ops.auth import (  # noqa: E402
    ApsAuthConfig,
    ApsAuthError,
    ApsThreeLeggedAuth,
    create_pkce_pair,
)


APS_HUBS_URL = "https://developer.api.autodesk.com/project/v1/hubs"


def _callback_handler(
    *,
    callback_path: str,
    expected_state: str,
    result: dict[str, str],
) -> type[BaseHTTPRequestHandler]:
    class CallbackHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            if parsed.path != callback_path:
                self.send_error(404)
                return

            query = parse_qs(parsed.query)
            if query.get("state", [""])[0] != expected_state:
                result["error"] = "OAuth state mismatch"
                self._reply(400, "Authentication failed: state mismatch.")
                return
            if query.get("error"):
                result["error"] = query["error"][0]
                self._reply(400, "Authentication was denied or failed.")
                return

            code = query.get("code", [""])[0]
            if not code:
                result["error"] = "Missing authorization code"
                self._reply(400, "Authentication failed: missing code.")
                return

            result["code"] = code
            self._reply(200, "Authentication successful. You can close this window.")

        def _reply(self, status: int, message: str) -> None:
            body = (
                "<!doctype html><html><body>"
                f"<h2>{message}</h2>"
                "</body></html>"
            ).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, _format: str, *_args: object) -> None:
            return

    return CallbackHandler


def login(auth: ApsThreeLeggedAuth, *, wait_seconds: int, open_browser: bool) -> None:
    callback = urlparse(auth.config.callback_url)
    state = secrets.token_urlsafe(32)
    verifier, challenge = create_pkce_pair()
    result: dict[str, str] = {}
    handler = _callback_handler(
        callback_path=callback.path,
        expected_state=state,
        result=result,
    )
    server = HTTPServer((callback.hostname or "127.0.0.1", callback.port or 0), handler)
    server.timeout = 1

    authorization_url = auth.build_authorization_url(
        state=state,
        code_challenge=challenge,
    )
    print("Open this URL to sign in with Autodesk:")
    print(authorization_url)
    print(f"\nWaiting for callback at {auth.config.callback_url} ...")
    if open_browser:
        webbrowser.open(authorization_url)

    deadline = time.monotonic() + wait_seconds
    try:
        while time.monotonic() < deadline and not result:
            server.handle_request()
    finally:
        server.server_close()

    if "error" in result:
        raise ApsAuthError(result["error"])
    if "code" not in result:
        raise ApsAuthError("Timed out waiting for Autodesk authentication callback")

    token = auth.exchange_code(code=result["code"], code_verifier=verifier)
    print("Authentication successful.")
    print(f"Token saved securely to: {auth.store.path}")
    print(f"Expires in: {int(token.get('expires_in', 3600))} seconds")
    print("Access and refresh token values were not printed.")


def print_status(auth: ApsThreeLeggedAuth) -> None:
    print(json.dumps(auth.status(), ensure_ascii=False, indent=2))


def refresh(auth: ApsThreeLeggedAuth) -> None:
    token = auth.store.load()
    if not token or not token.get("refresh_token"):
        raise ApsAuthError("No refresh token is stored. Run login first.")
    refreshed = auth.refresh(str(token["refresh_token"]))
    print("Token refreshed.")
    print(f"Expires in: {int(refreshed.get('expires_in', 3600))} seconds")


def check_hubs(auth: ApsThreeLeggedAuth) -> None:
    response = requests.get(
        APS_HUBS_URL,
        headers=auth.authorization_headers(),
        timeout=auth.config.timeout_seconds,
    )
    if not response.ok:
        raise ApsAuthError(
            f"APS hubs check failed ({response.status_code}): {response.text[:500]}"
        )
    hubs = response.json().get("data", [])
    print(f"Connection successful. Accessible hubs: {len(hubs)}")
    for hub in hubs:
        attributes = hub.get("attributes", {})
        print(f"- {attributes.get('name', '(unnamed)')} | {hub.get('id', '')}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Autodesk APS 3LO authentication")
    subparsers = parser.add_subparsers(dest="command", required=True)

    login_parser = subparsers.add_parser("login", help="Sign in via browser")
    login_parser.add_argument("--wait", type=int, default=180)
    login_parser.add_argument("--no-browser", action="store_true")

    subparsers.add_parser("status", help="Show token status without token values")
    subparsers.add_parser("refresh", help="Refresh the stored token")
    subparsers.add_parser("check", help="Verify data:read by listing accessible hubs")
    subparsers.add_parser("logout", help="Delete the locally stored token")
    args = parser.parse_args(argv)

    try:
        config = ApsAuthConfig.from_env()
        auth = ApsThreeLeggedAuth(config)
        if args.command == "login":
            login(auth, wait_seconds=args.wait, open_browser=not args.no_browser)
        elif args.command == "status":
            print_status(auth)
        elif args.command == "refresh":
            refresh(auth)
        elif args.command == "check":
            check_hubs(auth)
        elif args.command == "logout":
            print("Local token deleted." if auth.store.delete() else "No local token found.")
        return 0
    except (ApsAuthError, requests.RequestException, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
