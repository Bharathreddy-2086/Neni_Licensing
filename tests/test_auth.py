from __future__ import annotations

import os
import tempfile
import asyncio
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx

APP_DIR = Path(__file__).resolve().parents[1] / "app"
import sys
sys.path.insert(0, str(APP_DIR))

from auth import AuthConfigurationError, AuthService, hash_password, verify_password


class AuthenticationTests(unittest.TestCase):
    def test_frontend_assets_are_public_but_api_stays_authenticated(self):
        with patch.dict(os.environ, {
            "OMES_ENV": "production",
            "OMES_BIND_ADDRESS": "127.0.0.1",
            "OMES_ADMIN_USERNAME": "company-admin",
            "OMES_ADMIN_PASSWORD_HASH": hash_password("correct horse battery staple"),
            "OMES_SESSION_SECRET": "s" * 48,
        }, clear=True):
            from review.api import app

            async def fetch_assets_and_api():
                transport = httpx.ASGITransport(app=app)
                async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
                    assets = [await client.get(path) for path in (
                        "/app.js", "/app.css", "/mobile.css", "/favicon.svg",
                    )]
                    api_response = await client.get("/api/databases")
                    return assets, api_response

            assets, api_response = asyncio.run(fetch_assets_and_api())
            self.assertEqual([response.status_code for response in assets], [200, 200, 200, 200])
            self.assertEqual(api_response.status_code, 401)

    def test_jobs_endpoint_loads_catalog_in_fresh_app_process(self):
        with tempfile.TemporaryDirectory() as temp_dir, patch.dict(os.environ, {
            "OMES_ENV": "development",
            "OMES_BIND_ADDRESS": "127.0.0.1",
            "OMES_DEV_FULL_ACCESS": "0",
            "OMES_DATA_DIR": temp_dir,
        }, clear=True):
            from auth import get_auth_service
            from catalog import catalog
            from review import api

            get_auth_service.cache_clear()
            original_catalog = api.CATALOG
            api.CATALOG = Path(temp_dir) / "catalog.db"
            connection = catalog.connect(api.CATALOG)
            job_id = catalog.create_job(connection, temp_dir)
            connection.close()
            token = get_auth_service().create_session()

            async def fetch_jobs():
                transport = httpx.ASGITransport(app=api.app)
                async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
                    client.cookies.set("omes_session", token)
                    return await client.get("/api/jobs")

            try:
                response = asyncio.run(fetch_jobs())
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(response.json()["items"][0]["job_id"], job_id)
            finally:
                api.CATALOG = original_catalog
                get_auth_service.cache_clear()

    def test_viewer_can_read_trial_summary_but_not_license_details(self):
        with tempfile.TemporaryDirectory() as temp_dir, patch.dict(os.environ, {
            "OMES_ENV": "development",
            "OMES_BIND_ADDRESS": "127.0.0.1",
            "OMES_DEV_FULL_ACCESS": "0",
            "OMES_DATA_DIR": temp_dir,
        }, clear=True):
            from auth import get_auth_service
            from review import api

            get_auth_service.cache_clear()
            original_catalog = api.CATALOG
            api.CATALOG = Path(temp_dir) / "catalog.db"
            principal = {
                "sub": "viewer-trial", "username": "viewer@example.com", "role": "viewer",
                "auth_method": "oidc", "groups": ["omes-viewers"],
            }
            token = get_auth_service().create_session(principal)

            async def fetch_status():
                transport = httpx.ASGITransport(app=api.app)
                async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
                    client.cookies.set("omes_session", token)
                    trial = await client.get("/api/license/trial")
                    details = await client.get("/api/license")
                    return trial, details

            try:
                trial, details = asyncio.run(fetch_status())
                self.assertEqual(trial.status_code, 200, trial.text)
                self.assertEqual(trial.json()["mode"], "trial")
                self.assertEqual(trial.json()["database_limit"], 2)
                self.assertNotIn("customer", trial.json())
                self.assertEqual(details.status_code, 403)
            finally:
                api.CATALOG = original_catalog
                get_auth_service.cache_clear()

    def test_password_hash_and_signed_session(self):
        password = "correct horse battery staple"
        password_hash = hash_password(password)
        self.assertTrue(verify_password(password, password_hash))
        self.assertFalse(verify_password("wrong password", password_hash))
        with tempfile.TemporaryDirectory(), patch.dict(os.environ, {
            "OMES_ENV": "production",
            "OMES_BIND_ADDRESS": "0.0.0.0",
            "OMES_ADMIN_USERNAME": "company-admin",
            "OMES_ADMIN_PASSWORD_HASH": password_hash,
            "OMES_SESSION_SECRET": "s" * 48,
        }, clear=False):
            service = AuthService()
            self.assertTrue(service.verify_login("company-admin", password, "127.0.0.1"))
            token = service.create_session()
            self.assertEqual(service.session_user(token)["sub"], "company-admin")
            self.assertIsNone(service.session_user(token + "tampered"))
            self.assertTrue(service.cookie_secure)

    def test_production_requires_provisioned_credentials(self):
        with patch.dict(os.environ, {"OMES_ENV": "production"}, clear=True):
            with self.assertRaises(AuthConfigurationError):
                AuthService()

    def test_dev_credentials_are_loopback_development_only(self):
        with patch.dict(os.environ, {
            "OMES_ENV": "development", "OMES_BIND_ADDRESS": "127.0.0.1",
        }, clear=True):
            service = AuthService()
            self.assertTrue(service.verify_login("dev", "dev", "127.0.0.1"))
        with patch.dict(os.environ, {
            "OMES_ENV": "development", "OMES_BIND_ADDRESS": "0.0.0.0",
        }, clear=True):
            with self.assertRaises(AuthConfigurationError):
                AuthService()

    def test_oidc_groups_map_only_allowlisted_users_to_roles(self):
        with patch.dict(os.environ, {
            "OMES_ENV": "production",
            "OMES_BIND_ADDRESS": "0.0.0.0",
            "OMES_ADMIN_USERNAME": "unused",
            "OMES_ADMIN_PASSWORD_HASH": "unused",
            "OMES_SESSION_SECRET": "s" * 48,
            "OMES_OIDC_DISCOVERY_URL": "https://id.example/.well-known/openid-configuration",
            "OMES_OIDC_CLIENT_ID": "omes-client",
            "OMES_OIDC_CLIENT_SECRET": "client-secret",
            "OMES_OIDC_REDIRECT_URI": "https://omes.example/api/auth/oidc/callback",
            "OMES_OIDC_ADMIN_GROUPS": "omes-admins",
            "OMES_OIDC_OPERATOR_GROUPS": "omes-operators",
            "OMES_OIDC_VIEWER_GROUPS": "omes-viewers",
        }, clear=False):
            service = AuthService()
            self.assertTrue(service.id_token_has_client_audience({"aud": "omes-client"}))
            self.assertTrue(service.id_token_has_client_audience({"aud": ["other-client", "omes-client"]}))
            self.assertFalse(service.id_token_has_client_audience({"aud": "prefix-omes-client"}))
            self.assertFalse(service.id_token_has_client_audience({"aud": ["other-client"]}))
            principal = service.oidc_role({
                "sub": "idp-user-123", "email": "ops@example.com",
                "preferred_username": "ops", "groups": ["omes-operators"],
            })
            self.assertEqual(principal["role"], "operator")
            token = service.create_session(principal)
            self.assertEqual(service.session_user(token)["sub"], "idp-user-123")
            self.assertIsNone(service.oidc_role({"sub": "external", "groups": ["other"]}))

    def test_viewer_session_cannot_submit_owner_decisions(self):
        with patch.dict(os.environ, {
            "OMES_ENV": "development",
            "OMES_BIND_ADDRESS": "127.0.0.1",
            "OMES_DEV_FULL_ACCESS": "0",
        }, clear=False):
            from auth import get_auth_service
            get_auth_service.cache_clear()
            from review.api import app

            service = get_auth_service()
            token = service.create_session({
                "sub": "viewer-1", "username": "viewer@example.com", "role": "viewer",
                "auth_method": "oidc", "groups": ["omes-viewers"],
            })

            async def submit_decision():
                transport = httpx.ASGITransport(app=app)
                async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
                    client.cookies.set("omes_session", token)
                    return await client.post(
                        "/api/decisions",
                        headers={"Origin": "http://testserver"},
                        json={"path": "missing.accdb", "owner_decision": "Retire"},
                    )

            response = asyncio.run(submit_decision())
            self.assertEqual(response.status_code, 403)
            get_auth_service.cache_clear()


if __name__ == "__main__":
    unittest.main()
