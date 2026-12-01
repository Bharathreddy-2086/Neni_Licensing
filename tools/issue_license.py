"""Issue an offline OMES license using a vendor-held OpenSSL RSA private key."""
from __future__ import annotations

import argparse
import base64
import json
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--customer", required=True)
    parser.add_argument("--license-id", required=True)
    parser.add_argument("--expires-at", required=True, help="ISO-8601 timestamp with timezone")
    parser.add_argument("--private-key", required=True, help="Vendor-held RSA PEM private key; never distribute")
    parser.add_argument("--output", required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--database-limit", type=int)
    group.add_argument("--unlimited", action="store_true")
    args = parser.parse_args()

    if args.database_limit is not None and args.database_limit < 1:
        parser.error("--database-limit must be positive")
    payload = {
        "issuer": "OMES",
        "license_id": args.license_id,
        "customer": args.customer,
        "issued_at": datetime.now(timezone.utc).isoformat(),
        "expires_at": args.expires_at,
        "database_limit": None if args.unlimited else args.database_limit,
    }
    signed = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    with tempfile.TemporaryDirectory(prefix="omes-license-sign-") as temp_dir:
        payload_path = Path(temp_dir) / "payload.json"
        signature_path = Path(temp_dir) / "signature.bin"
        payload_path.write_bytes(signed)
        try:
            subprocess.run(
                ["openssl", "dgst", "-sha256", "-sign", args.private_key,
                 "-out", str(signature_path), str(payload_path)],
                check=True, capture_output=True, text=True,
            )
        except FileNotFoundError:
            parser.error("OpenSSL is required on the offline license-issuing machine")
        except subprocess.CalledProcessError as exc:
            parser.error(f"OpenSSL could not sign the license: {exc.stderr.strip()}")
        signature = base64.urlsafe_b64encode(signature_path.read_bytes()).decode("ascii").rstrip("=")

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps({"payload": payload, "signature": signature}, indent=2) + "\n", encoding="utf-8")
    print(f"License written to {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
