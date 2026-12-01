from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

APP_DIR = Path(__file__).resolve().parents[1] / "app"
sys.path.insert(0, str(APP_DIR))

from discovery.jetdb_metadata import extract_access_metadata


class JetDbMetadataTests(unittest.TestCase):
    def test_extracts_local_linked_query_and_unique_relationship_counts(self):
        outputs = iter([
            "table\tApplicants\ntable   Applications\nlinked table\tRemoteAwards\n",
            """Table: Applicants
  Relationships:
    ApplicantsApplications  Applications.ApplicantID -> Applicants.ApplicantID
Table: Applications
  Relationships:
    ApplicantsApplications  Applications.ApplicantID -> Applicants.ApplicantID
    ApplicationsAwards      Awards.ApplicationID -> Applications.ApplicationID
""",
            "qryApproved\nqryPending\n",
            "Id,Name,Type,Database,Connect,ForeignName\n"
            "1,Applicants,1,,,\n"
            "2,RemoteAwards,6,Remote.accdb,,Awards\n",
        ])

        with patch(
            "discovery.jetdb_metadata.subprocess.run",
            side_effect=lambda *args, **kwargs: SimpleNamespace(
                returncode=0, stdout=next(outputs), stderr=""
            ),
        ):
            result = extract_access_metadata("jetdb", "sample.accdb")

        self.assertEqual(result["table_count"], 2)
        self.assertEqual(result["local_table_count"], 2)
        self.assertEqual(result["linked_table_count"], 1)
        self.assertEqual(result["linked_tables"], [{
            "name": "RemoteAwards", "linked_db": "Remote.accdb",
            "linked_table": "Awards", "type": "linked",
        }])
        self.assertEqual(result["query_count"], 2)
        self.assertEqual(result["relationship_count"], 2)


if __name__ == "__main__":
    unittest.main()