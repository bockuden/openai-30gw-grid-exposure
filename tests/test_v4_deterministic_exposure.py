from __future__ import annotations

import json
from pathlib import Path
import sqlite3
import shutil
from unittest import TestCase
from uuid import uuid4

from grid_stress_test.exposure.v4 import run_v4_deterministic_exposure


class V4DeterministicExposureTests(TestCase):
    def setUp(self) -> None:
        self.root = Path("data/cache") / f"v4-exposure-test-{uuid4().hex}"
        self.root.mkdir(parents=True)
        self.database_path = self.root / "v4.sqlite"
        self.baseline_metrics_path = self.root / "baseline.json"
        self.allocation_scenarios_path = self.root / "allocation.json"
        self.output_dir = self.root / "reports"
        self._build_database()
        self._write_inputs()

    def tearDown(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)

    def test_deterministic_exposure_builds_2030_rows(self) -> None:
        result = run_v4_deterministic_exposure(
            self.database_path,
            self.baseline_metrics_path,
            self.allocation_scenarios_path,
            self.output_dir,
        )
        self.assertEqual(2, result["scenario_count"])
        rows = json.loads((self.output_dir / "v4_ba_year_exposure.json").read_text(encoding="utf-8"))
        self.assertEqual(3, len(rows))
        erco = next(row for row in rows if row["scenario_id"] == "balanced_candidate_ba" and row["ba_code"] == "ERCO")
        self.assertEqual(2030, erco["year"])
        self.assertEqual(2025, erco["baseline_reference_year"])
        self.assertAlmostEqual(1200.0, erco["scenario_peak_mw"])
        self.assertAlmostEqual(20.0, erco["peak_growth_pct"])
        self.assertAlmostEqual(150.0, erco["planned_nameplate_delta_mw"])
        self.assertEqual("high", erco["exposure_level"])
        self.assertGreaterEqual(len(erco["source_manifest_ids"]), 3)

        summary = json.loads((self.output_dir / "v4_exposure_summary.json").read_text(encoding="utf-8"))
        balanced = next(row for row in summary if row["scenario_id"] == "balanced_candidate_ba")
        self.assertAlmostEqual(300.0, balanced["allocated_incremental_peak_mw"])

    def _build_database(self) -> None:
        connection = sqlite3.connect(self.database_path)
        connection.executescript(
            """
            CREATE TABLE company_capacity_target (
              source_manifest_id TEXT, company TEXT, target_year INTEGER, compute_mw REAL,
              scope TEXT, classification TEXT, source_confidence TEXT, source_url TEXT,
              statement_date TEXT, evidence_excerpt TEXT
            );
            CREATE TABLE generator_vintage (
              source_manifest_id TEXT, source_vintage TEXT, report_year INTEGER, source_sheet TEXT, source_row INTEGER,
              plant_id_eia INTEGER, generator_id TEXT, ba_code TEXT, state TEXT, generator_status TEXT, technology TEXT,
              nameplate_mw REAL, summer_capability_mw REAL, winter_capability_mw REAL,
              operating_date TEXT, planned_operating_date TEXT, retirement_date TEXT
            );
            CREATE TABLE ba_hourly_balance (
              source_manifest_id TEXT, ba_code TEXT, interval_end_local TEXT, interval_end_utc TEXT,
              reporting_timezone TEXT, demand_mw REAL, net_generation_mw REAL, total_interchange_mw REAL
            );
            """
        )
        connection.execute(
            "INSERT INTO company_capacity_target VALUES (?,?,?,?,?,?,?,?,?,?)",
            ("target-src", "OpenAI", 2030, 30000.0, "goal", "company_target", "platform_capture", "https://example.test", "2026-04-22", "30GW"),
        )
        generators = [
            ("gen-src", "2026-05", 2026, "Proposed", 1, 1, "A", "ERCO", "TX", "proposed", "gas", 200.0, 200.0, 200.0, None, "2030-06-01", None),
            ("gen-src", "2026-05", 2026, "Retired", 2, 2, "B", "ERCO", "TX", "retired", "coal", 50.0, 50.0, 50.0, None, None, "2030-10-01"),
            ("gen-src", "2026-05", 2026, "Proposed", 3, 3, "C", "MISO", "IL", "proposed", "wind", 25.0, 25.0, 25.0, None, "2030-01-01", None),
        ]
        connection.executemany("INSERT INTO generator_vintage VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", generators)
        hourly = [
            ("hourly-erco-1", "ERCO", "2025-01-01T01:00:00", "2025-01-01T07:00:00+00:00", "EST", 1000.0, 700.0, 50.0),
            ("hourly-erco-2", "ERCO", "2025-07-01T01:00:00", "2025-07-01T06:00:00+00:00", "EST", 900.0, 650.0, 40.0),
            ("hourly-miso-1", "MISO", "2025-01-01T01:00:00", "2025-01-01T07:00:00+00:00", "EST", 500.0, 450.0, 25.0),
            ("hourly-miso-2", "MISO", "2025-07-01T01:00:00", "2025-07-01T06:00:00+00:00", "EST", 450.0, 430.0, 15.0),
        ]
        connection.executemany("INSERT INTO ba_hourly_balance VALUES (?,?,?,?,?,?,?,?)", hourly)
        connection.commit()
        connection.close()

    def _write_inputs(self) -> None:
        self.baseline_metrics_path.write_text(
            json.dumps(
                [
                    {
                        "ba_code": "ERCO",
                        "year": 2025,
                        "quality_status": "accepted_for_historical_screening",
                        "quality_rationale": "ok",
                        "annual_peak_demand_mw": 1000.0,
                        "peak_hour_net_generation_to_demand_ratio": 0.7,
                        "peak_period_net_import_share_pct": 30.0,
                    },
                    {
                        "ba_code": "MISO",
                        "year": 2025,
                        "quality_status": "accepted_with_exclusions",
                        "quality_rationale": "minor gap",
                        "annual_peak_demand_mw": 500.0,
                        "peak_hour_net_generation_to_demand_ratio": 0.9,
                        "peak_period_net_import_share_pct": 10.0,
                    },
                ]
            ),
            encoding="utf-8",
        )
        self.allocation_scenarios_path.write_text(
            json.dumps(
                [
                    {
                        "scenario_id": "balanced_candidate_ba",
                        "ba_code": "ERCO",
                        "allocation_mw": 200.0,
                        "classification": "derived",
                        "allocation_rule": "neutral",
                    },
                    {
                        "scenario_id": "balanced_candidate_ba",
                        "ba_code": "MISO",
                        "allocation_mw": 100.0,
                        "classification": "derived",
                        "allocation_rule": "neutral",
                    },
                    {
                        "scenario_id": "texas_concentrated",
                        "ba_code": "ERCO",
                        "allocation_mw": 300.0,
                        "classification": "sensitivity_only",
                        "allocation_rule": "texas weighted",
                    },
                ]
            ),
            encoding="utf-8",
        )
