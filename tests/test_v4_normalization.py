from __future__ import annotations

import json
from pathlib import Path
import sqlite3
import shutil
from unittest import TestCase
from uuid import uuid4

from openpyxl import Workbook

from grid_stress_test.storage.v4_sqlite import normalize_v4_snapshot


class V4NormalizationTests(TestCase):
    def setUp(self) -> None:
        self.root = Path("data/cache") / f"v4-normalization-test-{uuid4().hex}"
        self.snapshot = self.root / "snapshots" / "v4-2026-07-14"
        (self.snapshot / "artifacts" / "eia930_ba_hourly_2019_2025").mkdir(parents=True)
        (self.snapshot / "artifacts" / "eia860m_2024_05").mkdir(parents=True)
        (self.snapshot / "artifacts" / "eia860m_2026_05").mkdir(parents=True)
        (self.snapshot / "artifacts" / "openai_30gw_2030_official_account_capture").mkdir(parents=True)

    def tearDown(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)

    def test_normalize_v4_snapshot_builds_expected_tables(self) -> None:
        eia930_path = self.snapshot / "artifacts" / "eia930_ba_hourly_2019_2025" / "all_ba_hourly_2025_01.json"
        eia930_path.write_text(json.dumps({
            "response": {
                "data": [
                    {"respondent": "ERCO", "period": "2025-01-01T00", "type": "D", "value": "100", "value-units": "megawatthours"},
                    {"respondent": "ERCO", "period": "2025-01-01T00", "type": "NG", "value": "80", "value-units": "megawatthours"},
                    {"respondent": "ERCO", "period": "2025-01-01T00", "type": "TI", "value": "20", "value-units": "megawatthours"},
                    {"respondent": "ERCO", "period": "2025-01-01T01", "type": "D", "value": "110", "value-units": "megawatthours"},
                    {"respondent": "ERCO", "period": "2025-01-01T01", "type": "NG", "value": "85", "value-units": "megawatthours"},
                    {"respondent": "PACE", "period": "2025-01-01T00", "type": "D", "value": "200", "value-units": "megawatthours"},
                    {"respondent": "PACE", "period": "2025-01-01T00", "type": "NG", "value": "190", "value-units": "megawatthours"},
                    {"respondent": "PACE", "period": "2025-01-01T00", "type": "TI", "value": "10", "value-units": "megawatthours"},
                    {"respondent": "PACE", "period": "2025-01-01T01", "type": "D", "value": "210", "value-units": "megawatthours"},
                    {"respondent": "PACE", "period": "2025-01-01T01", "type": "NG", "value": "205", "value-units": "megawatthours"},
                    {"respondent": "US48", "respondent-name": "United States Lower 48", "period": "2025-01-01T00", "type": "D", "value": "300", "value-units": "megawatthours"},
                    {"respondent": "TEX", "respondent-name": "Texas", "period": "2025-01-01T00", "type": "D", "value": "100", "value-units": "megawatthours"},
                ]
            }
        }), encoding="utf-8")

        self._write_workbook(
            self.snapshot / "artifacts" / "eia860m_2024_05" / "generator_inventory.xlsx",
            operating_ba="ERCO",
            planned_ba="PACE",
        )
        self._write_workbook(
            self.snapshot / "artifacts" / "eia860m_2026_05" / "generator_inventory.xlsx",
            operating_ba="ERCO",
            planned_ba="PACE",
        )

        openai_path = self.snapshot / "artifacts" / "openai_30gw_2030_official_account_capture" / "official_account_capture.bin"
        openai_path.write_text(
            json.dumps(
                {
                    "url": "https://x.com/OpenAINewsroom/status/example",
                    "author_name": "OpenAI Newsroom",
                    "html": "<blockquote><p>In January 2025, we committed to generating 10GW of compute. Now, we're planning for 30GW of compute by 2030.</p><a>April 22, 2026</a></blockquote>",
                }
            ),
            encoding="utf-8",
        )

        index = {
            "registry_id": "v4-openai-30gw-source-registry-2026-07-14",
            "snapshot_id": "v4-2026-07-14",
            "state": "complete",
            "artifacts": [
                {
                    "artifact_id": "eia930_ba_hourly_2019_2025",
                    "requirement": "required",
                    "availability": "downloaded",
                    "member_count": 1,
                    "members": [self._member("eia930_ba_hourly_2019_2025", "all_ba_hourly_2025_01", "artifacts/eia930_ba_hourly_2019_2025/all_ba_hourly_2025_01.json")],
                },
                {
                    "artifact_id": "eia860m_2024_05",
                    "requirement": "required",
                    "availability": "downloaded",
                    "member_count": 1,
                    "members": [self._member("eia860m_2024_05", "generator_inventory", "artifacts/eia860m_2024_05/generator_inventory.xlsx")],
                },
                {
                    "artifact_id": "eia860m_2026_05",
                    "requirement": "required",
                    "availability": "downloaded",
                    "member_count": 1,
                    "members": [self._member("eia860m_2026_05", "generator_inventory", "artifacts/eia860m_2026_05/generator_inventory.xlsx")],
                },
                {
                    "artifact_id": "openai_30gw_2030_official_account_capture",
                    "requirement": "required",
                    "availability": "downloaded",
                    "member_count": 1,
                    "members": [self._member("openai_30gw_2030_official_account_capture", "official_account_capture", "artifacts/openai_30gw_2030_official_account_capture/official_account_capture.bin")],
                },
                {
                    "artifact_id": "openai_stargate_named_sites",
                    "requirement": "manual_exception",
                    "availability": "excluded",
                    "member_count": 0,
                    "members": [],
                },
                {
                    "artifact_id": "eia930a_reference_tables",
                    "requirement": "context_only",
                    "availability": "excluded",
                    "member_count": 0,
                    "members": [],
                },
            ],
        }
        index_path = self.snapshot / "snapshot-index.json"
        index_path.write_text(json.dumps(index), encoding="utf-8")

        database_path = self.root / "v4.sqlite"
        summary = normalize_v4_snapshot(index_path, database_path)

        self.assertEqual("v4-2026-07-14", summary["snapshot_id"])
        self.assertEqual(4, summary["source_members"])
        self.assertEqual(6, summary["artifact_status_rows"])
        self.assertEqual(4, summary["ba_hourly_balance"])
        self.assertEqual(2, summary["eia930_balancing_authorities"])
        self.assertEqual(2, summary["excluded_eia930_aggregate_source_rows"])
        self.assertEqual(4, summary["generator_vintage"])
        self.assertEqual(2, summary["company_capacity_target"])
        self.assertEqual(0, summary["company_site"])
        self.assertEqual(4, summary["normalized_members"])

        with sqlite3.connect(database_path) as connection:
            hourly = connection.execute("SELECT ba_code, demand_mw, net_generation_mw, total_interchange_mw FROM ba_hourly_balance ORDER BY ba_code, interval_end_utc").fetchall()
            self.assertEqual(4, len(hourly))
            self.assertEqual(("ERCO", 100.0, 80.0, 20.0), hourly[0])
            entities = connection.execute(
                "SELECT entity_code, entity_type FROM eia930_entity WHERE entity_code IN ('TEX','US48') ORDER BY entity_code"
            ).fetchall()
            self.assertEqual([("TEX", "region_aggregate"), ("US48", "us_aggregate")], entities)
            targets = connection.execute("SELECT target_year, compute_mw FROM company_capacity_target ORDER BY target_year").fetchall()
            self.assertEqual([(2029, 10000.0), (2030, 30000.0)], targets)
            generators = connection.execute("SELECT count(*) FROM generator_vintage WHERE ba_code IS NOT NULL").fetchone()[0]
            self.assertEqual(4, generators)
            states = connection.execute("SELECT DISTINCT state FROM generator_vintage ORDER BY state").fetchall()
            self.assertEqual([("TX",), ("UT",)], states)

    def _member(self, artifact_id: str, member_id: str, local_path: str) -> dict[str, object]:
        return {
            "source_manifest_id": f"v4-2026-07-14:{artifact_id}:{member_id}:deadbeef0000",
            "snapshot_id": "v4-2026-07-14",
            "artifact_id": artifact_id,
            "member_id": member_id,
            "local_path": local_path,
            "sha256": "deadbeef0000deadbeef0000deadbeef0000deadbeef0000deadbeef0000abcd",
            "registered_url": "https://example.test/source",
            "final_url": "https://example.test/final",
            "retrieved_at": "2026-07-14T00:00:00+00:00",
            "media_type": "application/json",
            "format": "json_api",
            "scope": "fixture scope",
            "period": "fixture period",
            "units": ["fixture unit"],
            "availability": "downloaded",
        }

    def _write_workbook(self, path: Path, *, operating_ba: str, planned_ba: str) -> None:
        workbook = Workbook()
        operating = workbook.active
        operating.title = "Operating"
        planned = workbook.create_sheet("Planned")
        headers = [
            "Plant Id",
            "Generator Id",
            "State",
            "Balancing Authority Code",
            "Status",
            "Technology",
            "Energy Source Code",
            "Nameplate Capacity (MW)",
            "Net Summer Capacity (MW)",
            "Net Winter Capacity (MW)",
            "Operating Month",
            "Operating Year",
            "Planned Operation Month",
            "Planned Operation Year",
            "Retirement Month",
            "Retirement Year",
        ]
        operating.append(headers)
        operating.append([1, "GEN1", "TX", operating_ba, "OP", "Natural Gas", "NG", 100, 95, 105, 1, 2020, None, None, None, None])
        planned.append(headers)
        planned.append([2, "GEN2", "UT", planned_ba, "PL", "Solar", "SUN", 50, 45, 40, None, None, 6, 2027, None, None])
        workbook.save(path)
