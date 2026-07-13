from __future__ import annotations

from datetime import UTC, datetime
import shutil
import sqlite3
from pathlib import Path
import unittest

from grid_stress_test.capacity.v3 import (
    _build_capacity_ledger_rows,
    _delay_months,
    _iso_ne_membership_from_ba_code,
    _project_outcome,
    GeneratorVintageRow,
)


class V3CapacityPhase6Tests(unittest.TestCase):
    def test_iso_ne_membership_uses_source_ba_only(self) -> None:
        self.assertEqual(("included", "ISNE"), _iso_ne_membership_from_ba_code("ISNE"))
        self.assertEqual(("excluded", "PJM"), _iso_ne_membership_from_ba_code("PJM"))
        self.assertEqual(("unresolved", "missing"), _iso_ne_membership_from_ba_code(None))

    def test_project_outcome_and_delay(self) -> None:
        planned = GeneratorVintageRow(
            source_manifest_id="planned",
            source_vintage_date=datetime(2024, 5, 1, tzinfo=UTC),
            report_year=2024,
            plant_id_eia=1,
            generator_id="G1",
            status="proposed",
            technology="solar",
            nameplate_mw=10.0,
            summer_capability_mw=None,
            winter_capability_mw=None,
            membership_status="included",
            operating_date=None,
            planned_operating_date=datetime(2025, 1, 1, tzinfo=UTC),
            retirement_date=None,
        )
        later = GeneratorVintageRow(
            source_manifest_id="later",
            source_vintage_date=datetime(2026, 5, 1, tzinfo=UTC),
            report_year=2026,
            plant_id_eia=1,
            generator_id="G1",
            status="operating",
            technology="solar",
            nameplate_mw=10.0,
            summer_capability_mw=None,
            winter_capability_mw=None,
            membership_status="included",
            operating_date=datetime(2025, 4, 1, tzinfo=UTC),
            planned_operating_date=None,
            retirement_date=None,
        )
        self.assertEqual("completed", _project_outcome(planned, later))
        self.assertEqual(3, _delay_months(planned.planned_operating_date, later.operating_date))

    def test_capacity_ledger_reconciles_official_total(self) -> None:
        tmp_root = Path("tests/.tmp")
        tmp_root.mkdir(parents=True, exist_ok=True)
        case_dir = tmp_root / "phase6_case"
        if case_dir.exists():
            shutil.rmtree(case_dir)
        case_dir.mkdir(parents=True)
        database_path = case_dir / "phase6.sqlite"
        connection = sqlite3.connect(database_path)
        connection.row_factory = sqlite3.Row
        connection.executescript(
            """
            CREATE TABLE fca_capacity_obligation (
                source_manifest_id TEXT,
                fca_number INTEGER,
                capacity_commitment_period TEXT,
                resource_id TEXT,
                resource_name TEXT,
                capacity_zone TEXT,
                resource_type TEXT,
                obligation_stage TEXT,
                cso_mw REAL,
                source_worksheet TEXT,
                source_row INTEGER
            );
            CREATE TABLE fca_resource_metadata (
                source_manifest_id TEXT,
                fca_number INTEGER,
                capacity_commitment_period TEXT,
                resource_id TEXT,
                resource_status TEXT,
                resource_type TEXT,
                state TEXT,
                load_zone TEXT,
                summer_qual_mw REAL,
                winter_qual_mw REAL,
                fca_qual_mw REAL,
                source_worksheet TEXT,
                source_row INTEGER
            );
            CREATE TABLE resource_retirement (
                source_manifest_id TEXT,
                resource_id TEXT,
                request_or_bid_type TEXT,
                capacity_commitment_period TEXT,
                status TEXT,
                capacity_mw REAL,
                capacity_basis TEXT,
                effective_date TEXT,
                source_worksheet TEXT,
                source_row INTEGER
            );
            CREATE TABLE icr_related_values (
                source_manifest_id TEXT,
                fca_number INTEGER,
                capacity_commitment_period TEXT,
                calculation_stage TEXT,
                region_id TEXT,
                icr_mw REAL,
                hqicc_mw REAL,
                net_icr_mw REAL,
                representative_net_icr_mw REAL,
                value_status TEXT,
                source_worksheet TEXT,
                source_cells TEXT
            );
            """
        )
        obligation_rows = [
            ("m", 14, "2023-2024", "G1", "Gen Existing", "R", "Generator", "FCA_qualified_capacity", 100.0, "ws", 1),
            ("m", 14, "2023-2024", "G2", "Gen New", "R", "Generator", "FCA_qualified_capacity", 20.0, "ws", 2),
            ("m", 14, "2023-2024", "D1", "Demand", "R", "Demand", "FCA_qualified_capacity", 15.0, "ws", 3),
            ("m", 14, "2023-2024", "I1", "Import", "R", "Import", "FCA_qualified_capacity", 5.0, "ws", 4),
        ]
        metadata_rows = [
            ("m", 14, "2023-2024", "G1", "Existing", "Generator", "MA", "MA", 100.0, 100.0, 100.0, "ws", 1),
            ("m", 14, "2023-2024", "G2", "New", "Generator", "MA", "MA", 20.0, 20.0, 20.0, "ws", 2),
            ("m", 14, "2023-2024", "D1", "Existing", "Demand", "MA", "MA", 15.0, 15.0, 15.0, "ws", 3),
            ("m", 14, "2023-2024", "I1", "Existing", "Import", "HQ", "HQ", 5.0, 5.0, 5.0, "ws", 4),
        ]
        connection.executemany("INSERT INTO fca_capacity_obligation VALUES (?,?,?,?,?,?,?,?,?,?,?)", obligation_rows)
        connection.executemany("INSERT INTO fca_resource_metadata VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", metadata_rows)
        connection.execute(
            "INSERT INTO resource_retirement VALUES (?,?,?,?,?,?,?,?,?,?)",
            ("r", "X", "Retirement", "2023-2024", "approved", 7.0, "Analyzed MW Quantity", "2023-01-01", "ws", 1),
        )
        connection.execute(
            "INSERT INTO icr_related_values VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            ("i", 14, "2023-2024", "FCA", "ISO_NE_SYSTEM", 130.0, 5.0, 125.0, None, "actual", "ws", "A1"),
        )
        rows = _build_capacity_ledger_rows(connection)
        connection.close()
        self.assertEqual(1, len(rows))
        row = rows[0]
        self.assertTrue(row.official_total_reconciled)
        self.assertAlmostEqual(140.0, row.official_total_qualified_mw)
        self.assertAlmostEqual(100.0, row.existing_generator_qualified_mw)
        self.assertAlmostEqual(20.0, row.non_existing_generator_qualified_mw)
        self.assertAlmostEqual(15.0, row.demand_resource_qualified_mw)
        self.assertAlmostEqual(5.0, row.import_qualified_mw)
        self.assertAlmostEqual(15.0, row.surplus_vs_net_icr_mw)


if __name__ == "__main__":
    unittest.main()
