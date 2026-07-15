from __future__ import annotations

from pathlib import Path
import unittest

from grid_stress_test.adequacy.v3 import run_phase8_adequacy


class V3AdequacyPhase8Tests(unittest.TestCase):
    def test_phase8_writes_non_conclusive_screening_outputs(self) -> None:
        database = Path("data/processed/v3_iso_ne.sqlite")
        if not database.exists():
            self.skipTest("V3 integration database is intentionally absent from a clean clone")
        output_dir = Path("tests/.tmp/phase8_reports")
        output_dir.mkdir(parents=True, exist_ok=True)
        result = run_phase8_adequacy(database, output_dir)
        self.assertEqual(result["reconciliation_status"], "accepted_with_exclusions")
        self.assertEqual(result["row_count"], 20)
        self.assertEqual(result["assessable_rows"], 0)
        self.assertEqual(result["not_assessable_rows"], 20)
        report = Path(result["outputs"]["report"]).read_text(encoding="utf-8")
        self.assertIn("does not reproduce ISO-NE's ICR process", report)
        self.assertIn("2028-2030", report)


if __name__ == "__main__":
    unittest.main()
