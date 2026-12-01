"""Encrypted persistence and validation helpers for administrator-entered OIDC settings."""
from __future__ import annotations

import os
import secrets
import tempfile
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from authlib.integrations.starlette_client import OAuth
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

CONFIG_FIELDS = (
    "OMES_OIDC_DISCOVERY_URL",
    "OMES_OIDC_CLIENT_ID",
    "OMES_OIDC_CLIENT_SECRET",
    "OMES_OIDC_REDIRECT_URI",
    "OMES_OIDC_GROUP_CLAIM",
    "OMES_OIDC_ADMIN_GROUPS",
    "OMES_OIDC_OPERATOR_GROUPS",
    "OMES_OIDC_VIEWER_GROUPS",
)
CONFIG_FILENAME = "auth-settings.enc"
AAD = b"OMES OIDC settings v1"


def _key() -> bytes:
    secret = os.environ.get("OMES_SESSION_SECRET", "")
    if not secret and os.environ.get("OMES_ENV", "").lower() in {"development", "test"}:
        secret = "OMES-local-development-session-secret-do-not-deploy"
    if len(secret.encode("utf-8")) < 32:
        raise ValueError("Set OMES_SESSION_SECRET to 32+ characters before saving OIDC settings")
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=b"OMES-auth-config-v1", info=AAD).derive(secret.encode("utf-8"))


def settings_path(data_dir: str | Path) -> Path:
    return Path(data_dir) / CONFIG_FILENAME


def load_settings(data_dir: str | Path) -> dict[str, str]:
    path = settings_path(data_dir)
    if not path.exists():
        return {}
    raw = path.read_bytes()
    if len(raw) < 13:
        raise ValueError("Stored OIDC settings are malformed")
    plaintext = AESGCM(_key()).decrypt(raw[:12], raw[12:], AAD)
    import json
    value: Any = json.loads(plaintext.decode("utf-8"))
    if not isinstance(value, dict) or set(value) != set(CONFIG_FIELDS):
        raise ValueError("Stored OIDC settings have an unexpected format")
    return {key: str(value[key]) for key in CONFIG_FIELDS}


def save_settings(data_dir: str | Path, values: dict[str, str]) -> Path:
    import json

    if set(values) != set(CONFIG_FIELDS):
        raise ValueError("All OIDC settings fields must be provided")
    target = settings_path(data_dir)
    target.parent.mkdir(parents=True, exist_ok=True)
    nonce = secrets.token_bytes(12)
    ciphertext = AESGCM(_key()).encrypt(
        nonce, json.dumps(values, sort_keys=True, separators=(",", ":")).encode("utf-8"), AAD
    )
    fd, temporary_name = tempfile.mkstemp(prefix=".auth-settings-", dir=target.parent)
    try:
        with os.fdopen(fd, "wb") as output:
            output.write(nonce + ciphertext)
            output.flush()
            os.fsync(output.fileno())
        if os.name != "nt":
            os.chmod(temporary_name, 0o600)
        os.replace(temporary_name, target)
    finally:
        if os.path.exists(temporary_name):
            os.unlink(temporary_name)
    return target


def validate_settings(values: dict[str, str], *, development: bool) -> dict[str, str]:
    cleaned = {key: str(values.get(key, "")).strip() for key in CONFIG_FIELDS}
    for key in CONFIG_FIELDS[:5]:
        if not cleaned[key]:
            raise ValueError(f"{key} is required")
    discovery = urlsplit(cleaned["OMES_OIDC_DISCOVERY_URL"])
    redirect = urlsplit(cleaned["OMES_OIDC_REDIRECT_URI"])
    local_http_allowed = development and all(
        parsed.hostname in {"localhost", "127.0.0.1", "::1"} for parsed in (discovery, redirect)
    )
    if not local_http_allowed and (discovery.scheme != "https" or redirect.scheme != "https"):
        raise ValueError("OIDC discovery and callback URLs must use HTTPS")
    if not discovery.hostname or not redirect.hostname:
        raise ValueError("OIDC URLs must be absolute URLs with a hostname")
    if not cleaned["OMES_OIDC_ADMIN_GROUPS"] and not cleaned["OMES_OIDC_OPERATOR_GROUPS"] and not cleaned["OMES_OIDC_VIEWER_GROUPS"]:
        raise ValueError("Configure at least one group for admins, operators, or viewers")
    if len(cleaned["OMES_OIDC_CLIENT_SECRET"]) < 8:
        raise ValueError("The client secret must contain at least 8 characters")
    return cleaned


async def test_provider(values: dict[str, str]) -> dict[str, Any]:
    oauth = OAuth()
    oauth.register(
        name="setup_oidc",
        client_id=values["OMES_OIDC_CLIENT_ID"],
        client_secret=values["OMES_OIDC_CLIENT_SECRET"],
        server_metadata_url=values["OMES_OIDC_DISCOVERY_URL"],
        client_kwargs={"scope": "openid email profile", "code_challenge_method": "S256"},
    )
    metadata = await oauth.setup_oidc.load_server_metadata()
    for endpoint in ("issuer", "authorization_endpoint", "token_endpoint", "jwks_uri"):
        if not metadata.get(endpoint):
            raise ValueError(f"Provider discovery document is missing {endpoint}")
        if urlsplit(metadata[endpoint]).scheme != "https" and not (
            os.environ.get("OMES_ENV", "").lower() in {"development", "test"}
            and urlsplit(metadata[endpoint]).hostname in {"localhost", "127.0.0.1", "::1"}
        ):
            raise ValueError(f"Provider {endpoint} must use HTTPS")
    return {key: metadata[key] for key in (
        "issuer", "authorization_endpoint", "token_endpoint", "jwks_uri", "userinfo_endpoint"
    ) if metadata.get(key)}
