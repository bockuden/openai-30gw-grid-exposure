from __future__ import annotations

import tempfile
from pathlib import Path
import sqlite3
import unittest

from grid_stress_test.scenarios.v3_large_load import MANIFEST_ID, _build_large_load_rows, run_phase7_large_loads


class V3LargeLoadPhase7Tests(unittest.TestCase):
    def test_build_rows_contains_official_and_sensitivity_paths(self) -> None:
        rows = _build_large_load_rows()
        by_scenario = {}
        for row in rows:
            by_scenario.setdefault(row.scenario_id, {})[row.target_year] = row
        self.assertEqual(0.0, by_scenario["iso_ne_celt2026_large_load_official_near_term_zero"][2026].incremental_peak_mw)
        self.assertEqual("official", by_scenario["iso_ne_celt2026_large_load_official_near_term_zero"][2027].classification)
        self.assertAlmostEqual(135.0, by_scenario["iso_ne_celt2026_large_load_base"][2028].incremental_peak_mw)
        self.assertAlmostEqual(90.0, by_scenario["iso_ne_celt2026_large_load_low"][2029].incremental_peak_mw)
        self.assertAlmostEqual(180.0, by_scenario["iso_ne_celt2026_large_load_high"][2030].incremental_peak_mw)

    def test_phase7_runner_persists_rows(self) -> None:
        tmp_root = Path("tests/.tmp")
        tmp_root.mkdir(parents=True, exist_ok=True)
        case_dir = tmp_root / "phase7_case"
        if case_dir.exists():
            import shutil

            shutil.rmtree(case_dir)
        case_dir.mkdir(parents=True)
        database_path = case_dir / "phase7.sqlite"
        output_dir = case_dir / "reports"
        connection = sqlite3.connect(database_path)
        connection.execute(
            """
            CREATE TABLE source_manifest (
                source_manifest_id TEXT PRIMARY KEY
            )
            """
        )
        connection.execute("INSERT INTO source_manifest VALUES (?)", (MANIFEST_ID,))
        connection.commit()
        connection.close()
        result = run_phase7_large_loads(database_path, output_dir)
        self.assertEqual(17, result["row_count"])
        self.assertEqual(2, result["official_rows"])
        self.assertEqual(5, result["derived_rows"])
        self.assertEqual(10, result["sensitivity_only_rows"])
        self.assertTrue((output_dir / "v3_large_load_scenarios.csv").exists())


if __name__ == "__main__":
    unittest.main()
