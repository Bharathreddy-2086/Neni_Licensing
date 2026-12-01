"""Create production OMES admin environment values without storing a plaintext password."""
from __future__ import annotations

import getpass
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from auth import hash_password


def main() -> int:
    username = input("OMES administrator username: ").strip()
    if not username or len(username) > 200 or "=" in username or "\n" in username:
        print("Use a non-empty username of at most 200 characters without '=' or newlines.", file=sys.stderr)
        return 2
    password = getpass.getpass("Admin password (12+ characters): ")
    confirmation = getpass.getpass("Confirm password: ")
    if password != confirmation:
        print("Passwords do not match.", file=sys.stderr)
        return 2
    try:
        encoded_hash = hash_password(password)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print("Set these values in a protected environment file (mode 600 on Linux):")
    print("OMES_ADMIN_USERNAME=" + username)
    print("OMES_ADMIN_PASSWORD_HASH=" + encoded_hash)
    print("OMES_SESSION_SECRET=" + secrets.token_urlsafe(48))
    print("OMES_COOKIE_SECURE=1")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
