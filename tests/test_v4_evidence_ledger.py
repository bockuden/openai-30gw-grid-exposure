from __future__ import annotations

import json
from pathlib import Path
import sqlite3
import shutil
from unittest import TestCase
from uuid import uuid4

from grid_stress_test.evidence.v4 import run_v4_openai_evidence_ledger


class V4EvidenceLedgerTests(TestCase):
    def setUp(self) -> None:
        self.root = Path("data/cache") / f"v4-evidence-test-{uuid4().hex}"
        self.root.mkdir(parents=True)
        self.database_path = self.root / "v4.sqlite"
        self.output_dir = self.root / "reports"
        self._build_database()

    def tearDown(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)

    def test_openai_evidence_ledger_preserves_unknown_bucket(self) -> None:
        result = run_v4_openai_evidence_ledger(self.database_path, self.output_dir)
        self.assertEqual(2, result["company_target_rows"])
        self.assertEqual(0, result["reported_site_rows"])
        self.assertEqual("not_assessable", result["known_sites_floor_status"])
        self.assertEqual(30000.0, result["unallocated_or_geographically_unknown_mw_2030"])

        payload = json.loads((self.output_dir / "v4_openai_evidence_ledger.json").read_text(encoding="utf-8"))
        self.assertEqual(30000.0, payload["site_mapping_audit"]["unallocated_or_geographically_unknown_mw_2030"])

    def _build_database(self) -> None:
        connection = sqlite3.connect(self.database_path)
        connection.executescript(
            """
            CREATE TABLE company_capacity_target (
              source_manifest_id TEXT, company TEXT, target_year INTEGER, compute_mw REAL,
              scope TEXT, classification TEXT, source_confidence TEXT, source_url TEXT,
              statement_date TEXT, evidence_excerpt TEXT
            );
            CREATE TABLE company_site (
              source_manifest_id TEXT, site_id TEXT, site_name TEXT, state TEXT, county TEXT,
              lifecycle_status TEXT, location_precision TEXT, ba_mapping_status TEXT, ba_code TEXT,
              ba_mapping_source_manifest_id TEXT
            );
            CREATE TABLE snapshot_artifact_status (
              snapshot_id TEXT, artifact_id TEXT, requirement TEXT, availability TEXT, member_count INTEGER
            );
            """
        )
        connection.executemany(
            "INSERT INTO company_capacity_target VALUES (?,?,?,?,?,?,?,?,?,?)",
            [
                ("src", "OpenAI", 2029, 10000.0, "goal", "company_target", "platform_capture", "https://example.test", "2026-04-22", "10GW"),
                ("src", "OpenAI", 2030, 30000.0, "goal", "company_target", "platform_capture", "https://example.test", "2026-04-22", "30GW"),
            ],
        )
        connection.execute(
            "INSERT INTO snapshot_artifact_status VALUES (?,?,?,?,?)",
            ("v4-2026-07-14", "openai_stargate_named_sites", "manual_exception", "excluded", 0),
        )
        connection.commit()
        connection.close()
