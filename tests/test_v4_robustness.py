from __future__ import annotations

import json
from pathlib import Path
import sqlite3
import shutil
from unittest import TestCase
from uuid import uuid4

from grid_stress_test.robustness.v4 import run_v4_robustness_checks


class V4RobustnessTests(TestCase):
    def setUp(self) -> None:
        self.root = Path("data/cache") / f"v4-robustness-test-{uuid4().hex}"
        self.root.mkdir(parents=True)
        self.database_path = self.root / "v4.sqlite"
        self.baseline_metrics_path = self.root / "baseline.json"
        self.allocation_scenarios_path = self.root / "allocation.json"
        self.output_dir = self.root / "reports"
        self._build_database()
        self._write_inputs()

    def tearDown(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)

    def test_robustness_outputs_rank_stability_and_realization(self) -> None:
        result = run_v4_robustness_checks(
            self.database_path,
            self.baseline_metrics_path,
            self.allocation_scenarios_path,
            self.output_dir,
        )
        self.assertEqual(2, result["scenario_count"])
        self.assertEqual(8, result["rank_stability_rows"])
        summary = json.loads((self.output_dir / "v4_robustness_summary.json").read_text(encoding="utf-8"))
        self.assertEqual(2025, summary["reference_year"])
        self.assertEqual(3, summary["realization_outcomes"]["project_count"])
        self.assertAlmostEqual(33.33333333333333, summary["realization_outcomes"]["completion_rate_pct"])
        rank_rows = json.loads((self.output_dir / "v4_rank_stability.json").read_text(encoding="utf-8"))
        weather = [row for row in rank_rows if row["comparison_kind"] == "weather_year"]
        self.assertEqual(6, len(weather))

    def _build_database(self) -> None:
        connection = sqlite3.connect(self.database_path)
        connection.executescript(
            """
            CREATE TABLE generator_vintage (
              source_manifest_id TEXT, source_vintage TEXT, report_year INTEGER, source_sheet TEXT, source_row INTEGER,
              plant_id_eia INTEGER, generator_id TEXT, ba_code TEXT, state TEXT, generator_status TEXT, technology TEXT,
              nameplate_mw REAL, summer_capability_mw REAL, winter_capability_mw REAL,
              operating_date TEXT, planned_operating_date TEXT, retirement_date TEXT
            );
            """
        )
        source_rows = [
            ("src24", "2024-05", 2024, "Proposed", 1, 1, "A", "ERCO", "TX", "proposed", "solar", 100.0, 0.0, 0.0, None, "2027-01-01", None),
            ("src24", "2024-05", 2024, "Proposed", 2, 2, "B", "ERCO", "TX", "proposed", "solar", 50.0, 0.0, 0.0, None, "2028-01-01", None),
            ("src24", "2024-05", 2024, "Proposed", 3, 3, "C", "MISO", "IL", "proposed", "wind", 75.0, 0.0, 0.0, None, "2029-01-01", None),
            ("src26", "2026-05", 2026, "Later", 1, 1, "A", "ERCO", "TX", "operating", "solar", 100.0, 0.0, 0.0, None, "2027-01-01", None),
            ("src26", "2026-05", 2026, "Later", 2, 2, "B", "ERCO", "TX", "canceled", "solar", 50.0, 0.0, 0.0, None, "2028-01-01", None),
            ("src26", "2026-05", 2026, "Later", 3, 3, "C", "MISO", "IL", "proposed", "wind", 75.0, 0.0, 0.0, None, "2030-01-01", None),
        ]
        connection.executemany("INSERT INTO generator_vintage VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", source_rows)
        connection.commit()
        connection.close()

    def _write_inputs(self) -> None:
        rows = []
        for year, erco_peak, miso_peak in [(2023, 1000.0, 600.0), (2024, 1100.0, 650.0), (2025, 900.0, 700.0)]:
            rows.extend(
                [
                    {
                        "ba_code": "ERCO",
                        "year": year,
                        "quality_status": "accepted_for_historical_screening",
                        "annual_peak_demand_mw": erco_peak,
                        "peak_period_net_import_share_pct": 30.0,
                    },
                    {
                        "ba_code": "MISO",
                        "year": year,
                        "quality_status": "accepted_with_exclusions" if year == 2025 else "accepted_for_historical_screening",
                        "annual_peak_demand_mw": miso_peak,
                        "peak_period_net_import_share_pct": 10.0,
                    },
                ]
            )
        self.baseline_metrics_path.write_text(json.dumps(rows), encoding="utf-8")
        self.allocation_scenarios_path.write_text(
            json.dumps(
                [
                    {"scenario_id": "balanced_candidate_ba", "ba_code": "ERCO", "allocation_mw": 300.0},
                    {"scenario_id": "balanced_candidate_ba", "ba_code": "MISO", "allocation_mw": 150.0},
                    {"scenario_id": "texas_concentrated", "ba_code": "ERCO", "allocation_mw": 400.0},
                    {"scenario_id": "texas_concentrated", "ba_code": "MISO", "allocation_mw": 50.0},
                ]
            ),
            encoding="utf-8",
        )
