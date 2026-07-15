from __future__ import annotations

import json
from pathlib import Path
import shutil
from unittest import TestCase
from uuid import uuid4

from grid_stress_test.publish.v4 import build_v4_research_package


class V4PublishTests(TestCase):
    def setUp(self) -> None:
        self.root = Path("data/cache") / f"v4-publish-test-{uuid4().hex}"
        self.tables_dir = self.root / "tables"
        self.figures_dir = self.root / "figures"
        self.docs_dir = self.root / "docs"
        self.tables_dir.mkdir(parents=True)
        self._seed_inputs()

    def tearDown(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)

    def test_build_v4_research_package_writes_docs_and_figures(self) -> None:
        result = build_v4_research_package(
            tables_dir=self.tables_dir,
            figures_dir=self.figures_dir,
            docs_dir=self.docs_dir,
        )
        self.assertEqual(5, result["doc_count"])
        self.assertEqual(5, result["figure_count"])
        manifest = json.loads((self.tables_dir / "v4_research_package_manifest.json").read_text(encoding="utf-8"))
        self.assertIn("geometry_map_status", manifest)
        self.assertTrue((self.figures_dir / "v4_scenario_heatmap.svg").exists())
        self.assertTrue((self.docs_dir / "v4-methodology.md").exists())

    def _seed_inputs(self) -> None:
        (self.tables_dir / "v4_allocation_scenario_summary.json").write_text(json.dumps([
            {"scenario_id": "balanced_candidate_ba", "allocated_mw": 30000.0, "unallocated_or_geographically_unknown_mw": 0.0, "total_target_mw": 30000.0},
            {"scenario_id": "geographically_unknown", "allocated_mw": 0.0, "unallocated_or_geographically_unknown_mw": 30000.0, "total_target_mw": 30000.0},
        ]), encoding="utf-8")
        (self.tables_dir / "v4_exposure_summary.json").write_text(json.dumps([
            {"scenario_id": "balanced_candidate_ba", "ba_count": 2, "average_peak_growth_pct": 20.0, "average_import_dependency_pct": 10.0},
            {"scenario_id": "import_exposed_stress", "ba_count": 2, "average_peak_growth_pct": 25.0, "average_import_dependency_pct": 15.0},
        ]), encoding="utf-8")
        (self.tables_dir / "v4_ba_year_exposure.json").write_text(json.dumps([
            {"scenario_id": "balanced_candidate_ba", "ba_code": "ERCO", "peak_growth_pct": 30.0, "historical_import_dependency_pct": 20.0, "exposure_level": "high"},
            {"scenario_id": "balanced_candidate_ba", "ba_code": "MISO", "peak_growth_pct": 10.0, "historical_import_dependency_pct": 5.0, "exposure_level": "moderate"},
        ]), encoding="utf-8")
        (self.tables_dir / "v4_exposure_waterfall.json").write_text(json.dumps([
            {"scenario_id": "balanced_candidate_ba", "ba_code": "ERCO", "ai_incremental_peak_mw": 200.0, "planned_nameplate_delta_mw": 150.0},
            {"scenario_id": "balanced_candidate_ba", "ba_code": "MISO", "ai_incremental_peak_mw": 100.0, "planned_nameplate_delta_mw": 40.0},
        ]), encoding="utf-8")
        (self.tables_dir / "v4_robustness_summary.json").write_text(json.dumps({
            "weather_rank_stability": {"average_top10_overlap_rate": 0.95},
            "missing_data_sensitivity": {"average_top10_overlap_rate": 0.8},
            "realization_outcomes": {"completion_rate_pct": 50.0, "cancellation_rate_pct": 10.0},
        }), encoding="utf-8")
        (self.tables_dir / "v4_realization_outcomes.json").write_text(json.dumps([
            {"ba_code": "ERCO", "technology": "solar", "proposed_project_count_2024_05": 2, "proposed_nameplate_mw_2024_05": 300.0, "completed_count_by_2026_05": 1, "canceled_count_by_2026_05": 0, "still_proposed_count_by_2026_05": 1},
        ]), encoding="utf-8")
        (self.tables_dir / "v4_openai_evidence_ledger.json").write_text(json.dumps({
            "unallocated_or_geographically_unknown_mw_2030": 30000.0
        }), encoding="utf-8")
        (self.tables_dir / "v4_quality_control.json").write_text(json.dumps({
            "ba_year_rows": 10,
            "status_counts": {"accepted_for_historical_screening": 7, "accepted_with_exclusions": 2, "not_assessable": 1},
        }), encoding="utf-8")
