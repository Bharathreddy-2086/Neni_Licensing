from __future__ import annotations

import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

APP_DIR = Path(__file__).resolve().parents[1] / "app"
sys.path.insert(0, str(APP_DIR))

from catalog import catalog
from discovery.scanner import _walk, run_discovery
from review import api
from fastapi import HTTPException


class ScannerBoundaryTests(unittest.TestCase):
    def test_external_database_symlink_is_skipped(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            base = Path(temp_dir)
            root = base / "allowed"
            root.mkdir()
            outside = base / "outside.accdb"
            outside.write_bytes(b"outside")
            link = root / "linked.accdb"
            try:
                link.symlink_to(outside)
            except OSError as exc:
                self.skipTest(f"Symlinks unavailable: {exc}")
            self.assertEqual(list(_walk(root)), [])
            self.assertEqual(list(_walk(root, follow_symlinks=True)), [link])

    def test_scanner_rejects_too_many_paths(self):
        with tempfile.TemporaryDirectory() as temp_dir, patch.dict(os.environ, {
            "OMES_MAX_FILES_PER_SCAN": "1",
        }, clear=False):
            root = Path(temp_dir) / "estate"
            root.mkdir()
            (root / "one.mdb").write_bytes(b"1")
            (root / "two.mdb").write_bytes(b"2")
            with self.assertRaisesRegex(RuntimeError, "more than 1"):
                run_discovery([root], db_path=Path(temp_dir) / "catalog.db", worker_count=1)

    def test_scanner_enforces_active_job_limit_for_cli_entry(self):
        with tempfile.TemporaryDirectory() as temp_dir, patch.dict(os.environ, {
            "OMES_MAX_CONCURRENT_SCANS": "1",
        }, clear=False):
            root = Path(temp_dir) / "estate"
            root.mkdir()
            (root / "one.mdb").write_bytes(b"1")
            catalog_path = Path(temp_dir) / "catalog.db"
            conn = catalog.connect(catalog_path)
            catalog.create_job(conn, "already-running")
            conn.close()
            with self.assertRaisesRegex(RuntimeError, "Active scan limit"):
                run_discovery([root], db_path=catalog_path, worker_count=1)


class UploadBudgetTests(unittest.TestCase):
    def test_instance_upload_budget_counts_existing_uploaded_databases(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            base = Path(temp_dir)
            upload_root = base / "databases"
            session = upload_root / "session"
            session.mkdir(parents=True)
            (session / "prior.accdb").write_bytes(b"12345")
            with patch.object(api, "UPLOADS_DIR", upload_root), \
                    patch.object(api, "DATA_DIR", base), \
                    patch.dict(os.environ, {
                        "OMES_UPLOAD_MAX_TOTAL_BYTES": "4",
                        "OMES_UPLOAD_MAX_FOLDER_BYTES": "100",
                        "OMES_UPLOAD_MAX_FILE_BYTES": "100",
                        "OMES_UPLOAD_MAX_FILES": "10",
                        "OMES_UPLOAD_MAX_FILES_PER_FOLDER": "10",
                        "OMES_MIN_FREE_DISK_BYTES": "0",
                    }, clear=False):
                with self.assertRaises(HTTPException) as raised:
                    api._upload_limits(session)
                self.assertEqual(raised.exception.status_code, 413)


if __name__ == "__main__":
    unittest.main()
