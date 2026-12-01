from __future__ import annotations

import asyncio
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from starlette.requests import Request
from fastapi import HTTPException

APP_DIR = Path(__file__).resolve().parents[1] / "app"
sys.path.insert(0, str(APP_DIR))

from catalog import catalog
from review import repository
from review import api


class ReviewRepositoryTests(unittest.TestCase):
    def test_repeated_observations_of_same_source_are_not_copies(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = Path(temp_dir) / "catalog.db"
            conn = catalog.connect(db_path)
            try:
                for index in range(3):
                    job_id = catalog.create_job(conn, temp_dir)
                    catalog.upsert_file(conn, job_id, {
                        "path": "agency/source.accdb", "file_name": "source.accdb",
                        "absolute_path": str(Path(temp_dir) / "agency" / "source.accdb"),
                        "sha256": "d" * 64,
                    })
                    catalog.update_job(conn, job_id, status="complete")
                rows = conn.execute(
                    "SELECT is_duplicate,canonical_file_id FROM database_file"
                ).fetchall()
                self.assertEqual(len(rows), 3)
                self.assertTrue(all(row["is_duplicate"] == 0 for row in rows))
                self.assertTrue(all(row["canonical_file_id"] is None for row in rows))
            finally:
                conn.close()

    def test_exact_copy_label_is_scoped_to_distinct_paths_in_selected_job(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = Path(temp_dir) / "catalog.db"
            conn = catalog.connect(db_path)
            try:
                previous_job = catalog.create_job(conn, temp_dir)
                catalog.upsert_file(conn, previous_job, {
                    "path": "old/source.accdb", "file_name": "source.accdb",
                    "absolute_path": str(Path(temp_dir) / "old" / "source.accdb"),
                    "sha256": "e" * 64,
                })
                catalog.update_job(conn, previous_job, status="complete")

                current_job = catalog.create_job(conn, temp_dir)
                catalog.upsert_file(conn, current_job, {
                    "path": "agency/a-primary.accdb", "file_name": "primary.accdb",
                    "absolute_path": str(Path(temp_dir) / "agency" / "a-primary.accdb"),
                    "sha256": "e" * 64,
                })
                catalog.upsert_file(conn, current_job, {
                    "path": "agency/z-copy.accdb", "file_name": "copy.accdb",
                    "absolute_path": str(Path(temp_dir) / "agency" / "z-copy.accdb"),
                    "sha256": "e" * 64,
                })
                catalog.update_job(conn, current_job, status="complete")
            finally:
                conn.close()

            items = repository.list_databases(db_path, job_id=current_job)["items"]
            by_name = {item["file_name"]: item for item in items}
            self.assertFalse(by_name["primary.accdb"]["duplicate_in_job"])
            self.assertTrue(by_name["copy.accdb"]["duplicate_in_job"])
            self.assertTrue(all(item["is_duplicate"] for item in items))

    def test_exact_copies_across_jobs_point_to_canonical_database(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = Path(temp_dir) / "catalog.db"
            conn = catalog.connect(db_path)
            try:
                canonical_job = catalog.create_job(conn, temp_dir)
                canonical_id = catalog.upsert_file(conn, canonical_job, {
                    "path": "agency_a/original.accdb", "file_name": "original.accdb",
                    "sha256": "a" * 64,
                })
                catalog.update_job(conn, canonical_job, status="complete")
                copy_job = catalog.create_job(conn, temp_dir)
                copy_id = catalog.upsert_file(conn, copy_job, {
                    "path": "agency_b/copied.accdb", "file_name": "copied.accdb",
                    "sha256": "a" * 64,
                })
                catalog.update_job(conn, copy_job, status="complete")
                stored = conn.execute(
                    "SELECT is_duplicate,canonical_file_id FROM database_file WHERE file_id=?",
                    (copy_id,),
                ).fetchone()
                self.assertEqual(stored["is_duplicate"], 1)
                self.assertEqual(stored["canonical_file_id"], canonical_id)
                conn.execute("UPDATE database_file SET is_duplicate=0,canonical_file_id=NULL")
                conn.execute("DELETE FROM catalog_meta WHERE meta_key='duplicate_hash_backfill_v2'")
                conn.commit()
            finally:
                conn.close()

            migrated = catalog.connect(db_path)
            try:
                backfilled = migrated.execute(
                    "SELECT is_duplicate,canonical_file_id FROM database_file WHERE file_id=?",
                    (copy_id,),
                ).fetchone()
                self.assertEqual(backfilled["is_duplicate"], 1)
                self.assertEqual(backfilled["canonical_file_id"], canonical_id)
            finally:
                migrated.close()

            result = repository.get_database(None, db_path, file_id=copy_id)
            self.assertTrue(result["is_duplicate"])
            self.assertEqual(result["canonical_path"], "agency_a/original.accdb")

    def test_file_id_targets_the_selected_job_when_paths_collide(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = Path(temp_dir) / "catalog.db"
            conn = catalog.connect(db_path)
            try:
                file_ids = []
                for index in range(2):
                    job_id = catalog.create_job(conn, temp_dir)
                    file_id = catalog.upsert_file(conn, job_id, {
                        "path": "agency/shared.accdb", "file_name": "shared.accdb",
                    })
                    file_ids.append(file_id)
                    catalog.write_classification(
                        conn, file_id, {"recommendation": f"Job {index}"}, "config", "v1",
                    )
            finally:
                conn.close()

            first = repository.get_database(None, db_path, file_id=file_ids[0])
            second = repository.save_decision(
                "agency/shared.accdb", "Retire", "Reviewed first job", "reviewer", db_path,
                file_id=file_ids[0],
            )
            latest = repository.get_database(None, db_path, file_id=file_ids[1])
            self.assertEqual(first["recommendation"], "Job 0")
            self.assertEqual(second["file_id"], file_ids[0])
            self.assertEqual(latest["owner_decision"], "Pending")

    def test_existing_catalog_migrates_legacy_classification_constraint(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = Path(temp_dir) / "catalog.db"
            conn = catalog.connect(db_path)
            job_id = catalog.create_job(conn, temp_dir)
            file_id = catalog.upsert_file(conn, job_id, {
                "path": "agency/example.accdb", "file_name": "example.accdb",
            })
            catalog.write_classification(
                conn, file_id, {"recommendation": "Original"}, "config", "v1",
            )
            conn.close()

            legacy = sqlite3.connect(db_path)
            legacy.execute("DROP INDEX idx_class_one_current")
            legacy.execute("DROP INDEX idx_class_current")
            legacy.execute("DROP INDEX idx_class_file")
            legacy.execute("ALTER TABLE classification RENAME TO classification_previous")
            legacy.execute("""CREATE TABLE classification (
                classification_id TEXT PRIMARY KEY,
                file_id TEXT NOT NULL REFERENCES database_file(file_id),
                recommendation TEXT, confidence TEXT, score INTEGER,
                score_breakdown TEXT, reasons TEXT,
                owner_decision TEXT NOT NULL DEFAULT 'Pending',
                owner_decision_by TEXT, owner_decision_at TEXT, owner_justification TEXT,
                final_outcome TEXT,
                review_status TEXT NOT NULL DEFAULT 'pending',
                review_timestamp TEXT, reviewer_id TEXT,
                classification_version TEXT NOT NULL, config_hash TEXT NOT NULL,
                classified_at TEXT NOT NULL,
                bedrock_authorized INTEGER NOT NULL DEFAULT 0,
                is_current INTEGER NOT NULL DEFAULT 1,
                UNIQUE(file_id, is_current)
            )""")
            legacy.execute("INSERT INTO classification SELECT * FROM classification_previous")
            legacy.execute("DROP TABLE classification_previous")
            legacy.commit()
            legacy.close()

            migrated = catalog.connect(db_path)
            try:
                prior = migrated.execute(
                    "SELECT recommendation FROM classification WHERE is_current=1"
                ).fetchone()[0]
                self.assertEqual(prior, "Original")
                catalog.write_classification(
                    migrated, file_id, {"recommendation": "After upgrade"}, "config", "v1",
                )
                history = migrated.execute(
                    "SELECT recommendation FROM classification ORDER BY classified_at"
                ).fetchall()
                self.assertEqual([row[0] for row in history], ["Original", "After upgrade"])
            finally:
                migrated.close()

    def test_reclassification_preserves_multiple_history_rows(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = Path(temp_dir) / "catalog.db"
            conn = catalog.connect(db_path)
            try:
                job_id = catalog.create_job(conn, temp_dir)
                file_id = catalog.upsert_file(conn, job_id, {
                    "path": "agency/example.accdb", "file_name": "example.accdb",
                })
                for index in range(3):
                    catalog.write_classification(
                        conn, file_id, {"recommendation": f"Outcome {index}"}, "config", "v1",
                    )
                rows = conn.execute(
                    "SELECT recommendation, is_current FROM classification ORDER BY classified_at"
                ).fetchall()
                self.assertEqual(len(rows), 3)
                self.assertEqual(sum(row["is_current"] == 1 for row in rows), 1)
                self.assertEqual(rows[-1]["recommendation"], "Outcome 2")
            finally:
                conn.close()

    def test_database_records_expose_decision_attribution_for_export(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = Path(temp_dir) / "catalog.db"
            conn = catalog.connect(db_path)
            try:
                job_id = catalog.create_job(conn, temp_dir)
                catalog.upsert_file(conn, job_id, {
                    "path": "agency/example.accdb", "file_name": "example.accdb",
                })
                file_id = conn.execute("SELECT file_id FROM database_file").fetchone()[0]
                catalog.write_classification(
                    conn, file_id, {"recommendation": "Rebuild"}, "config", "v1",
                )
            finally:
                conn.close()

            result = repository.save_decision(
                "agency/example.accdb", "Retire", "No longer needed", "reviewer@example.com", db_path,
            )
            self.assertEqual(result["reviewer"], "reviewer@example.com")
            self.assertTrue(result["review_timestamp"])

    def test_detail_returns_recorded_object_counts_and_score_points(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = Path(temp_dir) / "catalog.db"
            conn = catalog.connect(db_path)
            try:
                job_id = catalog.create_job(conn, temp_dir)
                file_id = catalog.upsert_file(conn, job_id, {
                    "path": "agency/example.accdb", "file_name": "example.accdb",
                    "query_count": 4, "relationship_count": 2,
                    "tables": [{"name": "Clients", "rows": 12, "columns": [
                        {"name": "ClientId", "type": "LONG"},
                    ]}],
                })
                catalog.write_classification(conn, file_id, {
                    "recommendation": "Rebuild", "score": 17,
                    "score_breakdown": {"Tables": 10, "Forms": 7},
                    "form_count": 2, "report_count": 1, "macro_count": 3,
                }, "config", "v1")
            finally:
                conn.close()

            detail = repository.get_database(None, db_path, file_id=file_id)
            self.assertEqual(detail["query_count"], 4)
            self.assertEqual(detail["relationship_count"], 2)
            self.assertEqual(detail["form_count"], 2)
            self.assertEqual(detail["report_count"], 1)
            self.assertEqual(detail["macro_count"], 3)
            self.assertEqual(detail["score_breakdown"], {"Tables": 10, "Forms": 7})
            self.assertEqual(detail["tables_detail"][0]["columns"][0]["name"], "ClientId")

    def test_missing_table_row_count_is_not_fabricated_as_zero(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = Path(temp_dir) / "catalog.db"
            conn = catalog.connect(db_path)
            try:
                job_id = catalog.create_job(conn, temp_dir)
                file_id = catalog.upsert_file(conn, job_id, {
                    "path": "agency/example.accdb", "file_name": "example.accdb",
                    "tables": [{"name": "UnmeasuredTable"}],
                })
                row_count = conn.execute(
                    "SELECT row_count FROM db_table WHERE file_id=?", (file_id,),
                ).fetchone()[0]
                self.assertIsNone(row_count)
            finally:
                conn.close()


class FolderUploadTests(unittest.TestCase):
    @staticmethod
    def _request(payload: bytes) -> Request:
        sent = False

        async def receive():
            nonlocal sent
            if sent:
                return {"type": "http.disconnect"}
            sent = True
            return {"type": "http.request", "body": payload, "more_body": False}

        return Request({
            "type": "http", "method": "PUT", "path": "/upload",
            "headers": [(b"x-relative-path", b"new.accdb")],
        }, receive)

    def test_upload_stream_saves_file_with_current_limits(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root_dir = Path(temp_dir) / "uploads"
            upload_id = "12345678-1234-5678-1234-567812345678"
            upload_root = root_dir / upload_id
            upload_root.mkdir(parents=True)
            payload = b"sample Access database bytes"
            fake_license = SimpleNamespace(ensure_can_scan=lambda: None)

            with patch.object(api, "UPLOADS_DIR", root_dir), \
                    patch.object(api, "DATA_DIR", Path(temp_dir)), \
                    patch("licensing.get_license_manager", return_value=fake_license), \
                    patch.dict(os.environ, {
                        "OMES_UPLOAD_MAX_FILE_BYTES": "1024",
                        "OMES_UPLOAD_MAX_FOLDER_BYTES": "4096",
                        "OMES_UPLOAD_MAX_TOTAL_BYTES": "8192",
                        "OMES_UPLOAD_MAX_FILES_PER_FOLDER": "10",
                        "OMES_UPLOAD_MAX_FILES": "20",
                        "OMES_MIN_FREE_DISK_BYTES": "0",
                    }, clear=False):
                result = asyncio.run(api.upload_folder_file(upload_id, self._request(payload)))

            destination = upload_root / "new.accdb"
            self.assertEqual(result, {"path": "new.accdb", "size_bytes": len(payload)})
            self.assertEqual(destination.read_bytes(), payload)

    def test_configured_file_and_aggregate_upload_limits_are_enforced(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root_dir = Path(temp_dir) / "uploads"
            upload_id = "12345678-1234-5678-1234-567812345678"
            upload_root = root_dir / upload_id
            upload_root.mkdir(parents=True)
            (upload_root / "existing.accdb").write_bytes(b"1234")
            fake_license = SimpleNamespace(ensure_can_scan=lambda: None)

            with patch.object(api, "UPLOADS_DIR", root_dir), \
                    patch.object(api, "DATA_DIR", Path(temp_dir)), \
                    patch("licensing.get_license_manager", return_value=fake_license), \
                    patch.dict(os.environ, {
                        "OMES_UPLOAD_MAX_FILE_BYTES": "3",
                        "OMES_UPLOAD_MAX_TOTAL_BYTES": "5",
                        "OMES_UPLOAD_MAX_FILES": "10",
                        "OMES_MIN_FREE_DISK_BYTES": "0",
                    }, clear=False):
                with self.assertRaises(HTTPException) as aggregate_error:
                    asyncio.run(api.upload_folder_file(
                        upload_id, self._request(b"12"),
                    ))
                self.assertEqual(aggregate_error.exception.status_code, 413)
                self.assertFalse((upload_root / "new.accdb").exists())

                (upload_root / "existing.accdb").unlink()
                with self.assertRaises(HTTPException) as file_error:
                    asyncio.run(api.upload_folder_file(
                        upload_id, self._request(b"1234"),
                    ))
                self.assertEqual(file_error.exception.status_code, 413)
                self.assertFalse((upload_root / "new.accdb").exists())


if __name__ == "__main__":
    unittest.main()