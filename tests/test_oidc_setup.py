from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

APP_DIR = Path(__file__).resolve().parents[1] / "app"
sys.path.insert(0, str(APP_DIR))

from auth_setup import load_settings, save_settings, validate_settings


class OIDCSetupTests(unittest.TestCase):
    def setUp(self):
        self.settings = {
            "OMES_OIDC_DISCOVERY_URL": "https://identity.example.com/.well-known/openid-configuration",
            "OMES_OIDC_CLIENT_ID": "omes-client",
            "OMES_OIDC_CLIENT_SECRET": "secret-client-value",
            "OMES_OIDC_REDIRECT_URI": "https://omes.example.com/api/auth/oidc/callback",
            "OMES_OIDC_GROUP_CLAIM": "groups",
            "OMES_OIDC_ADMIN_GROUPS": "omes-admins",
            "OMES_OIDC_OPERATOR_GROUPS": "omes-operators",
            "OMES_OIDC_VIEWER_GROUPS": "omes-viewers",
        }

    def test_encrypted_settings_round_trip_does_not_store_plaintext(self):
        with tempfile.TemporaryDirectory() as temp_dir, patch.dict(os.environ, {
            "OMES_SESSION_SECRET": "session-key-for-test-only-0123456789abcdef",
        }, clear=False):
            path = save_settings(temp_dir, self.settings)
            encrypted = path.read_bytes()
            self.assertNotIn(self.settings["OMES_OIDC_CLIENT_SECRET"].encode(), encrypted)
            self.assertEqual(load_settings(temp_dir), self.settings)

    def test_production_requires_https_discovery_and_callback(self):
        invalid = dict(self.settings, OMES_OIDC_DISCOVERY_URL="http://identity.example.com/oidc")
        with self.assertRaises(ValueError):
            validate_settings(invalid, development=False)

    def test_role_allowlist_required(self):
        invalid = dict(self.settings, OMES_OIDC_ADMIN_GROUPS="", OMES_OIDC_OPERATOR_GROUPS="", OMES_OIDC_VIEWER_GROUPS="")
        with self.assertRaises(ValueError):
            validate_settings(invalid, development=False)


if __name__ == "__main__":
    unittest.main()
