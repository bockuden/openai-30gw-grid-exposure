from __future__ import annotations

import json
from pathlib import Path
import sqlite3
import shutil
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

from grid_stress_test.quality.v4 import run_v4_quality_control


class V4QualityTests(TestCase):
    def setUp(self) -> None:
        self.root = Path("data/cache") / f"v4-quality-test-{uuid4().hex}"
        self.root.mkdir(parents=True)
        self.database_path = self.root / "v4.sqlite"
        self.output_dir = self.root / "reports"
        self._build_database()

    def tearDown(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)

    def test_quality_control_classifies_ba_years(self) -> None:
        with (
            patch("grid_stress_test.quality.v4._hours_in_year", return_value=4),
            patch("grid_stress_test.quality.v4.USABLE_COVERAGE_EXCLUSION", 0.75),
        ):
            report = run_v4_quality_control(self.database_path, self.output_dir, audit_id="fixture-v4-quality")
        self.assertEqual("fixture-v4-quality", report["audit_id"])
        self.assertEqual(3, report["checks"]["ba_year_rows"])
        self.assertEqual(1, report["checks"]["status_counts"]["accepted_for_historical_screening"])
        self.assertEqual(1, report["checks"]["status_counts"]["accepted_with_exclusions"])
        self.assertEqual(1, report["checks"]["status_counts"]["not_assessable"])

        eligibility = json.loads((self.output_dir / "v4_ba_year_eligibility.json").read_text(encoding="utf-8"))
        statuses = {(row["ba_code"], row["year"]): row["status"] for row in eligibility}
        self.assertEqual("accepted_for_historical_screening", statuses[("GOOD", 2025)])
        self.assertEqual("accepted_with_exclusions", statuses[("ISSUE", 2025)])
        self.assertEqual("not_assessable", statuses[("GAP", 2025)])

    def _build_database(self) -> None:
        connection = sqlite3.connect(self.database_path)
        connection.executescript(
            """
            CREATE TABLE ba_hourly_balance (
              source_manifest_id TEXT, ba_code TEXT, interval_end_local TEXT, interval_end_utc TEXT,
              reporting_timezone TEXT, demand_mw REAL, net_generation_mw REAL, total_interchange_mw REAL,
              source_revision TEXT, source_period_label TEXT, source_row_count INTEGER
            );
            CREATE TABLE ba_hourly_balance_issue (
              source_manifest_id TEXT, ba_code TEXT, source_period_label TEXT, issue_type TEXT,
              raw_demand_mw REAL, raw_net_generation_mw REAL, raw_total_interchange_mw REAL, source_row_count INTEGER
            );
            """
        )

        def add_good(ba: str, local_label: str, demand: float) -> None:
            connection.execute(
                "INSERT INTO ba_hourly_balance VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                ("src", ba, f"{local_label}:00-05:00", f"{local_label}:00+00:00", "EST", demand, demand - 10, 10, "rev", local_label, 3),
            )

        for label in ("2025-01-01T00", "2025-01-01T01", "2025-01-01T02", "2025-01-01T03"):
            add_good("GOOD", label, 100.0)
        for label in ("2025-01-01T00", "2025-01-01T01", "2025-01-01T03"):
            add_good("ISSUE", label, 100.0)
        connection.execute(
            "INSERT INTO ba_hourly_balance_issue VALUES (?,?,?,?,?,?,?,?)",
            ("src", "ISSUE", "2025-01-01T02", "negative_demand_mw", -20.0, 30.0, -50.0, 3),
        )
        for label in ("2025-01-01T00", "2025-01-01T02"):
            add_good("GAP", label, 90.0)

        connection.commit()
        connection.close()
