from __future__ import annotations

import os
import sqlite3
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

APP_DIR = Path(__file__).resolve().parents[1] / "app"
import sys
sys.path.insert(0, str(APP_DIR))

from licensing import LicenseDenied, LicenseManager
from discovery.scanner import run_discovery


class LicenseManagerTests(unittest.TestCase):
    def test_trial_counts_distinct_hashes_not_paths(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = Path(temp_dir) / "catalog.db"
            manager = LicenseManager(db_path)
            manager.reserve_database("a" * 64, "one.accdb")
            manager.reserve_database("a" * 64, "copy.accdb")
            other_login = LicenseManager(db_path)
            other_login.reserve_database("b" * 64, "two.mdb")
            self.assertEqual(manager.status()["databases_used"], 2)
            with self.assertRaises(LicenseDenied):
                other_login.reserve_database("c" * 64, "three.accdb")

    def test_trial_cap_allows_rechecking_known_hashes_but_blocks_new_hash(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            manager = LicenseManager(Path(temp_dir) / "catalog.db")
            manager.reserve_database("a" * 64, "one.accdb")
            manager.reserve_database("b" * 64, "two.accdb")

            status = manager.ensure_can_scan()
            self.assertEqual(status["databases_remaining"], 0)
            manager.reserve_database("a" * 64, "renamed-copy.accdb")
            with self.assertRaises(LicenseDenied):
                manager.reserve_database("c" * 64, "third.accdb")

    def test_expired_trial_is_denied(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            manager = LicenseManager(Path(temp_dir) / "catalog.db")
            manager.reserve_database("a" * 64, "one.accdb")
            manager._now = lambda: datetime(2099, 1, 1, tzinfo=timezone.utc)
            with self.assertRaises(LicenseDenied):
                manager.ensure_can_scan()

    def test_developer_override_is_loopback_only_and_opt_in(self):
        with tempfile.TemporaryDirectory() as temp_dir, patch.dict(os.environ, {
            "OMES_ENV": "development",
            "OMES_DEV_FULL_ACCESS": "1",
            "OMES_BIND_ADDRESS": "127.0.0.1",
        }, clear=False):
            manager = LicenseManager(Path(temp_dir) / "catalog.db")
            self.assertEqual(manager.status()["mode"], "developer")
            os.environ["OMES_BIND_ADDRESS"] = "0.0.0.0"
            manager = LicenseManager(Path(temp_dir) / "catalog.db")
            self.assertEqual(manager.status()["mode"], "trial")

    def test_scanner_enforces_two_unique_databases_before_extraction(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "estate"
            root.mkdir()
            (root / "one.mdb").write_bytes(b"first database")
            (root / "copy.accdb").write_bytes(b"first database")
            (root / "two.mdb").write_bytes(b"second database")
            (root / "three.accdb").write_bytes(b"third database")
            catalog_path = Path(temp_dir) / "catalog.db"
            extracted: list[str] = []

            def extractor(path: Path) -> dict:
                extracted.append(path.name)
                return {"readable": True, "tables": []}

            run_discovery([root], db_path=catalog_path, worker_count=1,
                          batch_size=20, extractor=extractor)
            conn = sqlite3.connect(catalog_path)
            try:
                reserved = conn.execute("SELECT COUNT(*) FROM licensed_database").fetchone()[0]
                limited = conn.execute(
                    "SELECT COUNT(*) FROM database_file WHERE error_category='license_limit'"
                ).fetchone()[0]
            finally:
                conn.close()
            self.assertEqual(reserved, 2)
            self.assertEqual(limited, 1)
            self.assertEqual(len(extracted), 3)
            self.assertEqual(len(set(extracted) & {"two.mdb", "three.accdb"}), 1)

    def test_scanner_can_recheck_known_databases_after_trial_cap(self):
        from catalog import catalog as cat

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "estate"
            root.mkdir()
            first = root / "one.accdb"
            second = root / "two.accdb"
            first.write_bytes(b"first database")
            second.write_bytes(b"second database")
            catalog_path = Path(temp_dir) / "catalog.db"
            manager = LicenseManager(catalog_path)
            manager.reserve_database(cat.file_sha256(first), first.name)
            manager.reserve_database(cat.file_sha256(second), second.name)

            extracted: list[str] = []

            def extractor(path: Path) -> dict:
                extracted.append(path.name)
                return {"readable": True, "tables": []}

            run_discovery([root], db_path=catalog_path, worker_count=1,
                          batch_size=20, extractor=extractor)
            conn = sqlite3.connect(catalog_path)
            try:
                limit_errors = conn.execute(
                    "SELECT COUNT(*) FROM database_file WHERE error_category='license_limit'"
                ).fetchone()[0]
                reserved = conn.execute("SELECT COUNT(*) FROM licensed_database").fetchone()[0]
            finally:
                conn.close()
            self.assertEqual(set(extracted), {first.name, second.name})
            self.assertEqual(limit_errors, 0)
            self.assertEqual(reserved, 2)

    def test_scanner_keeps_unextracted_object_counts_unknown(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "estate"
            root.mkdir()
            (root / "unextracted.accdb").write_bytes(b"database bytes")
            db_path = Path(temp_dir) / "catalog.db"
            run_discovery([root], db_path=db_path, worker_count=1, extractor=None)
            conn = sqlite3.connect(db_path)
            try:
                row = conn.execute(
                    "SELECT table_count,local_table_count,linked_table_count,query_count,"
                    "relationship_count FROM database_file"
                ).fetchone()
            finally:
                conn.close()
            self.assertEqual(row, (None, None, None, None, None))


if __name__ == "__main__":
    unittest.main()
