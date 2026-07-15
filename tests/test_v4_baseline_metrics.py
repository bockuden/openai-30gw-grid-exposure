from __future__ import annotations

import json
from pathlib import Path
import sqlite3
import shutil
from unittest import TestCase
from uuid import uuid4

from grid_stress_test.metrics.v4 import run_v4_baseline_metrics


class V4BaselineMetricsTests(TestCase):
    def setUp(self) -> None:
        self.root = Path("data/cache") / f"v4-baseline-test-{uuid4().hex}"
        self.root.mkdir(parents=True)
        self.database_path = self.root / "v4.sqlite"
        self.eligibility_path = self.root / "eligibility.json"
        self.output_dir = self.root / "reports"
        self._build_database()
        self._write_eligibility()

    def tearDown(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)

    def test_baseline_metrics_uses_eligible_rows_and_computes_growth(self) -> None:
        result = run_v4_baseline_metrics(self.database_path, self.eligibility_path, self.output_dir)
        self.assertEqual(2, result["eligible_ba_year_rows"])
        payload = json.loads((self.output_dir / "v4_baseline_ba_metrics.json").read_text(encoding="utf-8"))
        self.assertEqual(2, len(payload))
        first, second = payload
        self.assertEqual("TEST", first["ba_code"])
        self.assertEqual(2024, first["year"])
        self.assertIsNone(first["peak_demand_growth_pct"])
        self.assertEqual(2025, second["year"])
        self.assertAlmostEqual(10.0, second["peak_demand_growth_pct"], places=6)
        self.assertAlmostEqual(20.0, second["peak_period_net_import_share_pct"], places=6)
        self.assertEqual(50.0, second["planned_additions_nameplate_mw_current_vintage"])
        self.assertEqual(25.0, second["planned_retirements_nameplate_mw_current_vintage"])

    def _build_database(self) -> None:
        connection = sqlite3.connect(self.database_path)
        connection.executescript(
            """
            CREATE TABLE ba_hourly_balance (
              source_manifest_id TEXT, ba_code TEXT, interval_end_local TEXT, interval_end_utc TEXT,
              reporting_timezone TEXT, demand_mw REAL, net_generation_mw REAL, total_interchange_mw REAL,
              source_revision TEXT, source_period_label TEXT, source_row_count INTEGER
            );
            CREATE TABLE generator_vintage (
              source_manifest_id TEXT, source_vintage TEXT, report_year INTEGER, source_sheet TEXT, source_row INTEGER,
              plant_id_eia INTEGER, generator_id TEXT, ba_code TEXT, state TEXT, generator_status TEXT, technology TEXT,
              nameplate_mw REAL, summer_capability_mw REAL, winter_capability_mw REAL,
              operating_date TEXT, planned_operating_date TEXT, retirement_date TEXT
            );
            """
        )
        rows = [
            ("src", "TEST", "2024-01-01T00:00-05:00", "2024-01-01T05:00:00+00:00", "EST", 100.0, 90.0, 10.0, "rev", "2024-01-01T00", 3),
            ("src", "TEST", "2024-07-01T00:00-05:00", "2024-07-01T05:00:00+00:00", "EST", 100.0, 80.0, 20.0, "rev", "2024-07-01T00", 3),
            ("src", "TEST", "2024-12-15T00:00-05:00", "2024-12-15T05:00:00+00:00", "EST", 95.0, 90.0, 5.0, "rev", "2024-12-15T00", 3),
            ("src", "TEST", "2025-01-01T00:00-05:00", "2025-01-01T05:00:00+00:00", "EST", 110.0, 88.0, 22.0, "rev", "2025-01-01T00", 3),
            ("src", "TEST", "2025-07-01T00:00-05:00", "2025-07-01T05:00:00+00:00", "EST", 108.0, 95.0, 13.0, "rev", "2025-07-01T00", 3),
            ("src", "TEST", "2025-12-15T00:00-05:00", "2025-12-15T05:00:00+00:00", "EST", 102.0, 92.0, 10.0, "rev", "2025-12-15T00", 3),
            ("src", "DROP", "2025-01-01T00:00-05:00", "2025-01-01T05:00:00+00:00", "EST", 50.0, 40.0, 10.0, "rev", "2025-01-01T00", 3),
        ]
        connection.executemany("INSERT INTO ba_hourly_balance VALUES (?,?,?,?,?,?,?,?,?,?,?)", rows)
        generators = [
            ("src", "2026-05", 2026, "Planned", 2, 1, "G1", "TEST", "TX", "proposed", "solar", 50.0, 45.0, 40.0, None, "2025-06-01T00:00:00+00:00", None),
            ("src", "2026-05", 2026, "Retired", 3, 2, "G2", "TEST", "TX", "retired", "gas", 25.0, 25.0, 25.0, None, None, "2025-09-01T00:00:00+00:00"),
        ]
        connection.executemany("INSERT INTO generator_vintage VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", generators)
        connection.commit()
        connection.close()

    def _write_eligibility(self) -> None:
        self.eligibility_path.write_text(
            json.dumps(
                [
                    {"ba_code": "TEST", "year": 2024, "status": "accepted_for_historical_screening", "rationale": "ok"},
                    {"ba_code": "TEST", "year": 2025, "status": "accepted_with_exclusions", "rationale": "minor issue"},
                    {"ba_code": "DROP", "year": 2025, "status": "not_assessable", "rationale": "blocked"},
                ]
            ),
            encoding="utf-8",
        )
