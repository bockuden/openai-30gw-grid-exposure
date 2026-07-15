from __future__ import annotations

import json
from pathlib import Path
import sqlite3
import shutil
from unittest import TestCase
from uuid import uuid4

from grid_stress_test.scenarios.v4 import run_v4_allocation_scenarios


class V4AllocationScenarioTests(TestCase):
    def setUp(self) -> None:
        self.root = Path("data/cache") / f"v4-allocation-test-{uuid4().hex}"
        self.root.mkdir(parents=True)
        self.database_path = self.root / "v4.sqlite"
        self.baseline_metrics_path = self.root / "baseline.json"
        self.output_dir = self.root / "reports"
        self._build_database()
        self._write_baseline()

    def tearDown(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)

    def test_allocation_scenarios_reconcile_to_total_target(self) -> None:
        result = run_v4_allocation_scenarios(self.database_path, self.baseline_metrics_path, self.output_dir)
        self.assertEqual(7, result["scenario_count"])
        summary = json.loads((self.output_dir / "v4_allocation_scenario_summary.json").read_text(encoding="utf-8"))
        for row in summary:
            self.assertAlmostEqual(30000.0, row["allocated_mw"] + row["unallocated_or_geographically_unknown_mw"], places=6)
        known_sites = next(row for row in summary if row["scenario_id"] == "known_sites_floor")
        self.assertEqual(0.0, known_sites["allocated_mw"])
        self.assertEqual(30000.0, known_sites["unallocated_or_geographically_unknown_mw"])
        allocations = json.loads((self.output_dir / "v4_allocation_scenarios.json").read_text(encoding="utf-8"))
        balanced = [row for row in allocations if row["scenario_id"] == "balanced_candidate_ba"]
        self.assertAlmostEqual(30000.0, sum(row["allocation_mw"] for row in balanced), places=6)
        erco = next(row for row in balanced if row["ba_code"] == "ERCO")
        pace = next(row for row in balanced if row["ba_code"] == "PACE")
        self.assertGreater(erco["allocation_mw"], pace["allocation_mw"])
        self.assertEqual(2030, erco["target_year"])
        self.assertAlmostEqual(erco["allocation_mw"], erco["incremental_peak_mw"])
        self.assertIn("one row per scenario_id", erco["double_count_check"])
        texas_erco = next(
            row for row in allocations
            if row["scenario_id"] == "texas_concentrated" and row["ba_code"] == "ERCO"
        )
        self.assertEqual("TX", texas_erco["state_group"])
        self.assertGreater(texas_erco["allocation_mw"], erco["allocation_mw"])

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
            """
        )
        connection.execute(
            "INSERT INTO company_capacity_target VALUES (?,?,?,?,?,?,?,?,?,?)",
            ("src", "OpenAI", 2030, 30000.0, "goal", "company_target", "platform_capture", "https://example.test", "2026-04-22", "30GW"),
        )
        generators = [
            ("src", "2026-05", 2026, "Operating", 1, 1, "A", "ERCO", "TX", "operating", "gas", 100.0, 100.0, 100.0, None, None, None),
            ("src", "2026-05", 2026, "Operating", 2, 2, "B", "MISO", "IL", "operating", "wind", 100.0, 100.0, 100.0, None, None, None),
            ("src", "2026-05", 2026, "Operating", 3, 3, "C", "PACE", "UT", "operating", "solar", 100.0, 100.0, 100.0, None, None, None),
        ]
        connection.executemany("INSERT INTO generator_vintage VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", generators)
        connection.commit()
        connection.close()

    def _write_baseline(self) -> None:
        self.baseline_metrics_path.write_text(
            json.dumps(
                [
                    {"ba_code": "ERCO", "year": 2025, "annual_peak_demand_mw": 1000.0, "annual_net_import_hour_share_pct": 10.0},
                    {"ba_code": "MISO", "year": 2025, "annual_peak_demand_mw": 900.0, "annual_net_import_hour_share_pct": 30.0},
                    {"ba_code": "PACE", "year": 2025, "annual_peak_demand_mw": 800.0, "annual_net_import_hour_share_pct": 20.0},
                ]
            ),
            encoding="utf-8",
        )
