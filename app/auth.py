"""Single-admin authentication for the self-hosted OMES review console."""
from __future__ import annotations

import base64
import hashlib
import hmac
import ipaddress
import json
import os
import secrets
import threading
import time
from collections import defaultdict, deque
from functools import lru_cache
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from authlib.integrations.starlette_client import OAuth

SESSION_COOKIE = "omes_session"
SESSION_SECONDS = 60 * 60
PASSWORD_ITERATIONS = 310_000
LOGIN_WINDOW_SECONDS = 15 * 60
LOGIN_MAX_FAILURES = 5


class AuthConfigurationError(RuntimeError):
    pass


def _is_loopback() -> bool:
    bind_address = os.environ.get("OMES_BIND_ADDRESS", "")
    try:
        return bind_address.lower() == "localhost" or ipaddress.ip_address(bind_address).is_loopback
    except ValueError:
        return False


def is_loopback_client(address: str | None) -> bool:
    if not address:
        return False
    try:
        return ipaddress.ip_address(address).is_loopback
    except ValueError:
        return False


def hash_password(password: str, *, salt: bytes | None = None) -> str:
    if len(password) < 12:
        raise ValueError("Production admin passwords must be at least 12 characters")
    salt = salt or secrets.token_bytes(16)
    derived = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PASSWORD_ITERATIONS)
    return "$".join(("pbkdf2_sha256", str(PASSWORD_ITERATIONS),
                     base64.urlsafe_b64encode(salt).decode("ascii").rstrip("="),
                     base64.urlsafe_b64encode(derived).decode("ascii").rstrip("=")))


def verify_password(password: str, encoded: str) -> bool:
    try:
        scheme, iterations, salt_text, expected_text = encoded.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        count = int(iterations)
        if count < 100_000 or count > 2_000_000:
            return False
        salt = base64.urlsafe_b64decode(salt_text + "=" * (-len(salt_text) % 4))
        expected = base64.urlsafe_b64decode(expected_text + "=" * (-len(expected_text) % 4))
    except (ValueError, TypeError):
        return False
    candidate = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, count)
    return hmac.compare_digest(candidate, expected)


class AuthService:
    def __init__(self) -> None:
        self.mode = os.environ.get("OMES_ENV", "production").lower()
        self.development = self.mode in {"development", "test"} and _is_loopback()
        if self.mode in {"development", "test"} and not self.development:
            raise AuthConfigurationError("Development authentication is permitted only on a loopback bind")
        self.username = os.environ.get("OMES_ADMIN_USERNAME", "")
        self.password_hash = os.environ.get("OMES_ADMIN_PASSWORD_HASH", "")
        secret = os.environ.get("OMES_SESSION_SECRET", "")
        from auth_setup import CONFIG_FIELDS, load_settings

        data_dir = Path(os.environ.get("OMES_DATA_DIR", Path(__file__).resolve().parent / "output"))
        saved = load_settings(data_dir)
        oidc = {key: os.environ.get(key, "").strip() or saved.get(key, "") for key in CONFIG_FIELDS}
        self.oidc_discovery_url = oidc["OMES_OIDC_DISCOVERY_URL"]
        self.oidc_client_id = oidc["OMES_OIDC_CLIENT_ID"]
        self.oidc_client_secret = oidc["OMES_OIDC_CLIENT_SECRET"]
        self.oidc_redirect_uri = oidc["OMES_OIDC_REDIRECT_URI"]
        self.oidc_group_claim = oidc["OMES_OIDC_GROUP_CLAIM"] or "groups"
        self.admin_groups = self._csv_value(oidc["OMES_OIDC_ADMIN_GROUPS"])
        self.operator_groups = self._csv_value(oidc["OMES_OIDC_OPERATOR_GROUPS"])
        self.viewer_groups = self._csv_value(oidc["OMES_OIDC_VIEWER_GROUPS"])
        oidc_values = (self.oidc_discovery_url, self.oidc_client_id,
                       self.oidc_client_secret, self.oidc_redirect_uri)
        self.oidc_enabled = any(oidc_values)
        if self.oidc_enabled and not all(oidc_values):
            raise AuthConfigurationError(
                "OIDC requires OMES_OIDC_DISCOVERY_URL, OMES_OIDC_CLIENT_ID, "
                "OMES_OIDC_CLIENT_SECRET, and OMES_OIDC_REDIRECT_URI"
            )
        if self.oidc_enabled and not (self.admin_groups or self.operator_groups or self.viewer_groups):
            raise AuthConfigurationError("Configure at least one OMES_OIDC_*_GROUPS allowlist")
        if self.oidc_enabled:
            discovery = urlsplit(self.oidc_discovery_url)
            redirect = urlsplit(self.oidc_redirect_uri)
            local_http_allowed = self.development and all(
                parsed.hostname in {"localhost", "127.0.0.1", "::1"}
                for parsed in (discovery, redirect)
            )
            if not local_http_allowed and (discovery.scheme != "https" or redirect.scheme != "https"):
                raise AuthConfigurationError("OIDC discovery and redirect URLs must use HTTPS")
            if not discovery.hostname or not redirect.hostname:
                raise AuthConfigurationError("OIDC URLs must be absolute URLs with a hostname")
        if self.development:
            self.username = self.username or "dev"
            self.session_secret = secret.encode("utf-8") if secret else b"OMES-local-development-session-secret-do-not-deploy"
        else:
            if not self.oidc_enabled and (not self.username or not self.password_hash):
                raise AuthConfigurationError("Set OMES_ADMIN_USERNAME and OMES_ADMIN_PASSWORD_HASH")
            if len(secret.encode("utf-8")) < 32:
                raise AuthConfigurationError("OMES_SESSION_SECRET must contain at least 32 characters")
            self.session_secret = secret.encode("utf-8")
        self.cookie_secure = not self.development
        self.failures: dict[str, deque[float]] = defaultdict(deque)
        self.failure_lock = threading.Lock()
        self.oauth = None
        if self.oidc_enabled:
            self.oauth = OAuth()
            self.oauth.register(
                name="omes_oidc",
                client_id=self.oidc_client_id,
                client_secret=self.oidc_client_secret,
                server_metadata_url=self.oidc_discovery_url,
                client_kwargs={"scope": "openid email profile", "code_challenge_method": "S256"},
            )

    @staticmethod
    def _csv_value(value: str) -> set[str]:
        return {part.strip() for part in value.split(",") if part.strip()}

    def oidc_role(self, userinfo: dict[str, Any]) -> dict[str, Any] | None:
        subject = userinfo.get("sub")
        raw_groups = userinfo.get(self.oidc_group_claim, [])
        groups = {raw_groups} if isinstance(raw_groups, str) else {
            value for value in raw_groups if isinstance(value, str)
        } if isinstance(raw_groups, list) else set()
        role = (
            "admin" if groups & self.admin_groups
            else "operator" if groups & self.operator_groups
            else "viewer" if groups & self.viewer_groups
            else None
        )
        if not subject or not role:
            return None
        email = userinfo.get("email")
        return {
            "sub": str(subject),
            "username": str(userinfo.get("preferred_username") or email or subject),
            "email": str(email or ""),
            "role": role,
            "groups": sorted(groups),
            "auth_method": "oidc",
        }

    def id_token_has_client_audience(self, userinfo: dict[str, Any]) -> bool:
        audience = userinfo.get("aud")
        if isinstance(audience, str):
            return hmac.compare_digest(audience, self.oidc_client_id)
        if isinstance(audience, list):
            return any(
                isinstance(value, str) and hmac.compare_digest(value, self.oidc_client_id)
                for value in audience
            )
        return False

    def verify_login(self, username: str, password: str, client_id: str) -> bool:
        now = time.monotonic()
        with self.failure_lock:
            attempts = self.failures[client_id]
            while attempts and now - attempts[0] > LOGIN_WINDOW_SECONDS:
                attempts.popleft()
            if len(attempts) >= LOGIN_MAX_FAILURES:
                return False

        if self.oidc_enabled and not self.development:
            valid = False
        elif self.development:
            valid = hmac.compare_digest(username, self.username) and hmac.compare_digest(password, "dev")
        else:
            valid = hmac.compare_digest(username, self.username) and verify_password(password, self.password_hash)
        with self.failure_lock:
            if valid:
                self.failures.pop(client_id, None)
            else:
                self.failures[client_id].append(now)
        return valid

    @staticmethod
    def _encode(value: bytes) -> str:
        return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")

    @staticmethod
    def _decode(value: str) -> bytes:
        return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))

    def create_session(self, principal: dict[str, Any] | None = None) -> str:
        principal = principal or {
            "sub": self.username,
            "username": self.username,
            "role": "admin",
            "auth_method": "local",
        }
        payload = self._encode(json.dumps({
            **principal,
            "exp": int(time.time()) + SESSION_SECONDS,
            "nonce": secrets.token_urlsafe(12),
        }, separators=(",", ":")).encode("utf-8"))
        signature = self._encode(hmac.new(self.session_secret, payload.encode("ascii"), hashlib.sha256).digest())
        return f"{payload}.{signature}"

    def session_user(self, token: str | None) -> dict[str, Any] | None:
        if not token or "." not in token:
            return None
        payload_part, signature_part = token.rsplit(".", 1)
        expected = hmac.new(self.session_secret, payload_part.encode("ascii"), hashlib.sha256).digest()
        try:
            if not hmac.compare_digest(expected, self._decode(signature_part)):
                return None
            payload: dict[str, Any] = json.loads(self._decode(payload_part))
            if not payload.get("sub") or payload.get("role") not in {"admin", "operator", "viewer"} \
                    or int(payload.get("exp", 0)) <= int(time.time()):
                return None
            return payload
        except (ValueError, TypeError, json.JSONDecodeError):
            return None

    def public_user(self, principal: dict[str, Any] | None = None) -> dict[str, str]:
        principal = principal or {"username": self.username, "role": "admin"}
        return {
            "username": str(principal.get("username", principal.get("sub", ""))),
            "email": str(principal.get("email", "")),
            "role": str(principal.get("role", "viewer")),
            "mode": "developer" if self.development else str(principal.get("auth_method", "production")),
        }


@lru_cache(maxsize=1)
def get_auth_service() -> AuthService:
    return AuthService()
