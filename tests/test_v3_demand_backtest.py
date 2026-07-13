from __future__ import annotations

from pathlib import Path
import json
import shutil
import sqlite3
import unittest

from grid_stress_test.backtest.v3_demand import run_v3_demand_backtest

WORKSPACE_TMP = Path("tests/.tmp")


class V3DemandBacktestTests(unittest.TestCase):
    def test_uses_registry_publication_cutoff_and_marks_proxy_only(self) -> None:
        root = self._reset_case_dir("published")
        db_path = root / "v3.sqlite"
        registry_path = root / "registry.json"
        self._write_registry(registry_path, published_on="2023-05-01")
        self._write_database(db_path)
        rows, summary = run_v3_demand_backtest(
            db_path,
            registry_path=registry_path,
            forecast_vintages=("2023",),
            min_coverage_ratio=0.0,
        )
        official = next(row for row in rows if row.evaluator_id == "official_celt")
        naive = next(row for row in rows if row.evaluator_id == "naive_last_season")
        self.assertEqual("complete_proxy_only", official.comparison_status)
        self.assertEqual("proxy_only_eia930_seasonal_peak", official.outcome_bridge_status)
        self.assertEqual("2023-05-01T23:59:59+00:00", official.cutoff_utc)
        self.assertEqual(2, naive.training_observation_count)
        self.assertEqual(1, summary["eligibility"]["completed_proxy_targets"])

    def test_rejects_missing_publication_state(self) -> None:
        root = self._reset_case_dir("missing_publication")
        db_path = root / "v3.sqlite"
        registry_path = root / "registry.json"
        self._write_registry(registry_path, published_on=None)
        self._write_database(db_path)
        with self.assertRaisesRegex(ValueError, "cannot establish published_on"):
            run_v3_demand_backtest(
                db_path,
                registry_path=registry_path,
                forecast_vintages=("2023",),
                min_coverage_ratio=0.0,
            )

    def _reset_case_dir(self, name: str) -> Path:
        WORKSPACE_TMP.mkdir(parents=True, exist_ok=True)
        root = WORKSPACE_TMP / name
        if root.exists():
            shutil.rmtree(root)
        root.mkdir(parents=True)
        return root

    def _write_registry(self, path: Path, *, published_on: str | None) -> None:
        registry = {
            "artifacts": [
                {
                    "id": "iso_ne_celt_2023",
                    "published_on": published_on,
                }
            ]
        }
        path.write_text(json.dumps(registry), encoding="utf-8")

    def _write_database(self, path: Path) -> None:
        with sqlite3.connect(path) as connection:
            connection.execute(
                """
                CREATE TABLE hourly_system_demand (
                    source_manifest_id TEXT NOT NULL,
                    respondent TEXT NOT NULL,
                    interval_end_local TEXT NOT NULL,
                    interval_end_utc TEXT NOT NULL,
                    reporting_timezone TEXT NOT NULL,
                    demand_mw REAL NOT NULL,
                    revision_id TEXT NOT NULL,
                    source_row INTEGER NOT NULL
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE celt_peak_forecast (
                    source_manifest_id TEXT NOT NULL,
                    forecast_vintage TEXT NOT NULL,
                    region_id TEXT NOT NULL,
                    season TEXT NOT NULL,
                    target_year INTEGER NOT NULL,
                    forecast_case TEXT NOT NULL,
                    peak_mw REAL NOT NULL,
                    peak_definition TEXT NOT NULL,
                    source_worksheet TEXT NOT NULL,
                    source_cells TEXT NOT NULL
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE source_manifest (
                    source_manifest_id TEXT PRIMARY KEY,
                    snapshot_id TEXT NOT NULL,
                    artifact_id TEXT NOT NULL,
                    member_id TEXT NOT NULL,
                    local_path TEXT NOT NULL,
                    sha256 TEXT NOT NULL,
                    registered_url TEXT,
                    final_url TEXT,
                    retrieved_at TEXT,
                    media_type TEXT,
                    format TEXT,
                    scope TEXT,
                    period TEXT,
                    units_json TEXT,
                    availability TEXT NOT NULL
                )
                """
            )
            connection.execute(
                """
                INSERT INTO source_manifest VALUES (
                    'manifest-2023', 'v3-test', 'iso_ne_celt_2023', 'workbook',
                    'fixture.xlsx', 'sha', NULL, NULL, NULL, NULL, 'xlsx',
                    'ISO_NE_SYSTEM', '2023-2032 forecast vintage', '[]', 'published'
                )
                """
            )
            connection.execute(
                """
                INSERT INTO celt_peak_forecast VALUES (
                    'manifest-2023', '2023', 'ISO_NE_SYSTEM', 'summer', 2023,
                    'net_peak', 128.0, 'net coincident system peak', 'ws', 'A1:B2'
                )
                """
            )
            for local, utc, demand in (
                ("2021-08-31T22:00:00-05:00", "2021-09-01T03:00:00+00:00", 100.0),
                ("2022-08-31T22:00:00-05:00", "2022-09-01T03:00:00+00:00", 110.0),
                ("2023-08-31T22:00:00-05:00", "2023-09-01T03:00:00+00:00", 130.0),
            ):
                connection.execute(
                    """
                    INSERT INTO hourly_system_demand VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    ("eia-fixture", "ISNE", local, utc, "EIA-reported EST (UTC-05:00)", demand, "r1", 1),
                )
            connection.commit()


if __name__ == "__main__":
    unittest.main()
