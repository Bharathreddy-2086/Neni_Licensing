"""Local trial metering and offline signed-license verification.

This limits normal application use. A self-hosted customer controlling the machine can
replace the application or erase its local state; use a licensing service if trial-reset
resistance is a business requirement.
"""
from __future__ import annotations

import base64
from contextlib import contextmanager
import hashlib
import hmac
import ipaddress
import json
import os
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

TRIAL_SECONDS = 24 * 60 * 60
TRIAL_DATABASE_LIMIT = 2
LICENSE_ISSUER = "OMES"


class LicenseDenied(RuntimeError):
    """The current installation is not entitled to start or continue a scan."""


class LicenseManager:
    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        bind_address = os.environ.get("OMES_BIND_ADDRESS", "")
        try:
            loopback_only = bind_address.lower() == "localhost" or ipaddress.ip_address(bind_address).is_loopback
        except ValueError:
            loopback_only = False
        self.dev_full_access = (
            os.environ.get("OMES_ENV", "").lower() in {"development", "test"}
            and os.environ.get("OMES_DEV_FULL_ACCESS") == "1"
            and loopback_only
        )

    def _connect(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.db_path), timeout=10, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout=10000")
        conn.execute("CREATE TABLE IF NOT EXISTS license_trial (singleton INTEGER PRIMARY KEY CHECK(singleton=1), started_at TEXT NOT NULL)")
        conn.execute("CREATE TABLE IF NOT EXISTS licensed_database (sha256 TEXT PRIMARY KEY, first_seen_at TEXT NOT NULL, file_name TEXT NOT NULL)")
        return conn

    @contextmanager
    def _connection(self):
        conn = self._connect()
        try:
            yield conn
        finally:
            conn.close()

    @staticmethod
    def _now() -> datetime:
        return datetime.now(timezone.utc)

    @staticmethod
    def _parse_time(value: str) -> datetime:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            raise ValueError("License times must include a timezone")
        return parsed.astimezone(timezone.utc)

    @staticmethod
    def _read_der(data: bytes, offset: int = 0) -> tuple[int, bytes, int]:
        if offset + 2 > len(data):
            raise ValueError("Truncated DER value")
        tag, first_length = data[offset], data[offset + 1]
        offset += 2
        if first_length & 0x80:
            count = first_length & 0x7f
            if count == 0 or count > 4 or offset + count > len(data):
                raise ValueError("Invalid DER length")
            length = int.from_bytes(data[offset:offset + count], "big")
            offset += count
        else:
            length = first_length
        end = offset + length
        if end > len(data):
            raise ValueError("Truncated DER content")
        return tag, data[offset:end], end

    @classmethod
    def _rsa_public_numbers(cls, pem: str) -> tuple[int, int]:
        body = "".join(line.strip() for line in pem.splitlines() if not line.startswith("-----"))
        der = base64.b64decode(body, validate=True)
        tag, outer, end = cls._read_der(der)
        if tag != 0x30 or end != len(der):
            raise ValueError("Invalid RSA public key DER")
        tag, first, offset = cls._read_der(outer)
        if tag == 0x02:
            tag, second, offset = cls._read_der(outer, offset)
            if tag != 0x02 or offset != len(outer):
                raise ValueError("Invalid PKCS#1 RSA public key")
            return int.from_bytes(first, "big"), int.from_bytes(second, "big")
        if tag != 0x30:
            raise ValueError("Unsupported public key format")
        tag, bit_string, offset = cls._read_der(outer, offset)
        if tag != 0x03 or offset != len(outer) or not bit_string or bit_string[0] != 0:
            raise ValueError("Invalid RSA SubjectPublicKeyInfo")
        tag, inner, inner_end = cls._read_der(bit_string[1:])
        if tag != 0x30 or inner_end != len(bit_string) - 1:
            raise ValueError("Invalid RSA key structure")
        tag, modulus, inner_offset = cls._read_der(inner)
        if tag != 0x02:
            raise ValueError("Invalid RSA modulus")
        tag, exponent, inner_offset = cls._read_der(inner, inner_offset)
        if tag != 0x02 or inner_offset != len(inner):
            raise ValueError("Invalid RSA exponent")
        modulus_value = int.from_bytes(modulus, "big")
        exponent_value = int.from_bytes(exponent, "big")
        if modulus_value.bit_length() < 2048:
            raise ValueError("RSA license keys must be at least 2048 bits")
        return modulus_value, exponent_value

    @classmethod
    def _verify_signature(cls, payload: dict[str, Any], signature: str) -> None:
        key_file = os.environ.get("OMES_LICENSE_PUBLIC_KEY_FILE")
        if not key_file:
            raise ValueError("OMES_LICENSE_PUBLIC_KEY_FILE is required for paid licenses")
        pem = Path(key_file).read_text(encoding="ascii")
        modulus, exponent = cls._rsa_public_numbers(pem)
        signed = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        signature_bytes = base64.urlsafe_b64decode(signature + "=" * (-len(signature) % 4))
        size = (modulus.bit_length() + 7) // 8
        if len(signature_bytes) != size:
            raise ValueError("Invalid license signature length")
        signature_number = int.from_bytes(signature_bytes, "big")
        if signature_number >= modulus:
            raise ValueError("Invalid license signature value")
        encoded = pow(signature_number, exponent, modulus).to_bytes(size, "big")
        digest_info = bytes.fromhex("3031300d060960864801650304020105000420") + hashlib.sha256(signed).digest()
        padding_size = size - len(digest_info) - 3
        expected = b"\x00\x01" + b"\xff" * max(0, padding_size) + b"\x00" + digest_info
        if padding_size < 8 or not hmac.compare_digest(encoded, expected):
            raise ValueError("Invalid license signature")

    def _paid_license(self) -> dict[str, Any] | None:
        path = os.environ.get("OMES_LICENSE_FILE")
        if not path:
            return None
        try:
            envelope = json.loads(Path(path).read_text(encoding="utf-8"))
            payload = envelope["payload"]
            self._verify_signature(payload, envelope["signature"])
            if payload.get("issuer") != LICENSE_ISSUER:
                raise ValueError("Unknown license issuer")
            if self._parse_time(payload["issued_at"]) > self._now():
                raise ValueError("License issue time is in the future")
            if self._parse_time(payload["expires_at"]) <= self._now():
                raise ValueError("License has expired")
            limit = payload.get("database_limit")
            if limit is not None and (not isinstance(limit, int) or limit < 1):
                raise ValueError("database_limit must be a positive integer or null")
            if not payload.get("customer") or not payload.get("license_id"):
                raise ValueError("License is missing customer or license_id")
            return payload
        except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
            raise LicenseDenied(f"Paid license could not be verified: {exc}") from exc

    def ensure_can_scan(self) -> dict[str, Any]:
        if self.dev_full_access:
            return {"mode": "developer", "unlimited": True}
        paid = self._paid_license()
        if paid:
            return {"mode": "licensed", "unlimited": paid.get("database_limit") is None,
                    "database_limit": paid.get("database_limit"), "customer": paid["customer"]}
        with self._connection() as conn:
            row = conn.execute("SELECT started_at FROM license_trial WHERE singleton=1").fetchone()
            used = conn.execute("SELECT COUNT(*) FROM licensed_database").fetchone()[0]
        if row is None:
            return {"mode": "trial", "started": False, "database_limit": TRIAL_DATABASE_LIMIT,
                    "databases_used": used, "databases_remaining": max(0, TRIAL_DATABASE_LIMIT - used)}
        started = self._parse_time(row["started_at"])
        expires = started + timedelta(seconds=TRIAL_SECONDS)
        if self._now() >= expires:
            raise LicenseDenied("The 24-hour trial has expired. Install a valid OMES license to scan more databases.")
        return {"mode": "trial", "started": True, "started_at": started.isoformat(),
                "expires_at": expires.isoformat(), "database_limit": TRIAL_DATABASE_LIMIT,
                "databases_used": used, "databases_remaining": TRIAL_DATABASE_LIMIT - used}

    def reserve_database(self, sha256: str, file_name: str) -> None:
        if self.dev_full_access:
            return
        paid = self._paid_license()
        with self._connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                existing = conn.execute("SELECT 1 FROM licensed_database WHERE sha256=?", (sha256,)).fetchone()
                if existing:
                    conn.commit()
                    return
                now = self._now()
                if paid is None:
                    row = conn.execute("SELECT started_at FROM license_trial WHERE singleton=1").fetchone()
                    if row is None:
                        started = now
                        conn.execute("INSERT INTO license_trial(singleton,started_at) VALUES(1,?)", (started.isoformat(),))
                    else:
                        started = self._parse_time(row["started_at"])
                    if now >= started + timedelta(seconds=TRIAL_SECONDS):
                        raise LicenseDenied("The 24-hour trial has expired. Install a valid OMES license to scan more databases.")
                    limit = TRIAL_DATABASE_LIMIT
                else:
                    limit = paid.get("database_limit")
                used = conn.execute("SELECT COUNT(*) FROM licensed_database").fetchone()[0]
                if limit is not None and used >= limit:
                    raise LicenseDenied(f"This license permits {limit} distinct database(s); the limit has been reached.")
                conn.execute("INSERT INTO licensed_database(sha256,first_seen_at,file_name) VALUES(?,?,?)",
                             (sha256, now.isoformat(), Path(file_name).name))
                conn.commit()
            except Exception:
                conn.rollback()
                raise

    def status(self) -> dict[str, Any]:
        if self.dev_full_access:
            return {"mode": "developer", "unlimited": True, "developer_access": True}
        paid = self._paid_license()
        with self._connection() as conn:
            row = conn.execute("SELECT started_at FROM license_trial WHERE singleton=1").fetchone()
            used = conn.execute("SELECT COUNT(*) FROM licensed_database").fetchone()[0]
        if paid:
            limit = paid.get("database_limit")
            return {"mode": "licensed", "customer": paid["customer"], "license_id": paid["license_id"],
                    "expires_at": paid["expires_at"], "database_limit": limit,
                    "databases_used": used, "databases_remaining": None if limit is None else max(0, limit - used),
                    "unlimited": limit is None}
        if row is None:
            return {"mode": "trial", "started": False, "database_limit": TRIAL_DATABASE_LIMIT,
                    "databases_used": used, "databases_remaining": max(0, TRIAL_DATABASE_LIMIT - used)}
        started = self._parse_time(row["started_at"])
        expires = started + timedelta(seconds=TRIAL_SECONDS)
        return {"mode": "trial", "started": True, "started_at": started.isoformat(),
                "expires_at": expires.isoformat(), "expired": self._now() >= expires,
                "database_limit": TRIAL_DATABASE_LIMIT, "databases_used": used,
                "databases_remaining": max(0, TRIAL_DATABASE_LIMIT - used)}


def get_license_manager(db_path: str | Path) -> LicenseManager:
    return LicenseManager(db_path)
