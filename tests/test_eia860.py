from datetime import UTC, datetime
import json
from pathlib import Path
import unittest
from uuid import uuid4

from openpyxl import Workbook

from grid_stress_test.contracts.enums import GeneratorStatus, PjmMembership, Technology
from grid_stress_test.ingestion.eia860 import (
    Eia860DownloadError,
    assess_mapping_diagnostics,
    download_eia860_workbook,
    normalize_eia860_row,
    parse_eia860_workbook,
    pjm_membership_from_ba_code,
)


FIXTURE_PATH = Path(__file__).parent / "fixtures" / "eia860" / "generator_rows.json"
VINTAGE = datetime(2026, 5, 1, tzinfo=UTC)


class Eia860Tests(unittest.TestCase):
    def setUp(self) -> None:
        self.rows = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))

    def test_planned_pjm_unit_normalizes_to_canonical_record(self) -> None:
        record = normalize_eia860_row(
            self.rows["planned"],
            sheet_kind="proposed",
            source_manifest_id="fixture",
            source_vintage_date=VINTAGE,
            report_year=2026,
        )
        self.assertEqual(GeneratorStatus.PROPOSED, record.generator_status)
        self.assertEqual(PjmMembership.INCLUDED, record.pjm_membership)
        self.assertEqual("eia_ba_code:PJM", record.membership_evidence)
        self.assertEqual(Technology.WIND, record.technology)
        self.assertEqual(datetime(2026, 5, 1, tzinfo=UTC), record.planned_operating_date)

    def test_missing_ba_is_unresolved_not_inferred_from_location(self) -> None:
        record = normalize_eia860_row(
            self.rows["operating"],
            sheet_kind="operating",
            source_manifest_id="fixture",
            source_vintage_date=VINTAGE,
            report_year=2026,
        )
        self.assertEqual(GeneratorStatus.STANDBY, record.generator_status)
        self.assertEqual(PjmMembership.UNRESOLVED, record.pjm_membership)
        self.assertEqual("eia_ba_code:missing", record.membership_evidence)

    def test_non_pjm_ba_is_explicitly_excluded(self) -> None:
        membership, evidence = pjm_membership_from_ba_code("MISO")
        self.assertEqual(PjmMembership.EXCLUDED, membership)
        self.assertEqual("eia_ba_code:MISO", evidence)

    def test_parser_finds_headers_without_fixed_column_positions(self) -> None:
        path = Path("data/cache") / f"eia860-parser-test-{uuid4().hex}.xlsx"
        workbook = Workbook()
        worksheet = workbook.active
        worksheet.title = "Planned"
        worksheet.append(["Inventory of Planned Generators"])
        worksheet.append([])
        worksheet.append(["Generator ID", "Technology", "Plant ID", "Balancing Authority Code", "Nameplate Capacity (MW)", "Planned Operation Year", "Planned Operation Month"])
        worksheet.append(["G-1", "Solar Photovoltaic", 99, "PJM", 12.5, 2027, 8])
        workbook.save(path)
        records, sheets, missing_ids, missing_capacity = parse_eia860_workbook(
            path, source_manifest_id="fixture", source_vintage_date=VINTAGE, report_year=2026
        )
        self.assertEqual(("Planned",), sheets)
        self.assertEqual(0, missing_ids)
        self.assertEqual(0, missing_capacity)
        self.assertEqual(1, len(records))
        self.assertEqual("G-1", records[0].generator_id)
        self.assertEqual(Technology.SOLAR, records[0].technology)

    def test_diagnostics_separate_membership_and_capacity(self) -> None:
        included = normalize_eia860_row(self.rows["planned"], sheet_kind="proposed", source_manifest_id="fixture", source_vintage_date=VINTAGE, report_year=2026)
        unresolved = normalize_eia860_row(self.rows["operating"], sheet_kind="operating", source_manifest_id="fixture", source_vintage_date=VINTAGE, report_year=2026)
        diagnostics = assess_mapping_diagnostics([included, unresolved], sheets_seen=("Operating", "Planned"))
        self.assertEqual(1, diagnostics.included_records)
        self.assertEqual(1, diagnostics.unresolved_records)
        self.assertEqual(140.3, diagnostics.included_nameplate_mw)

    def test_html_download_is_rejected_before_persistence(self) -> None:
        with self.assertRaisesRegex(Eia860DownloadError, "not an .xlsx workbook"):
            download_eia860_workbook("https://example.test/fake.xlsx", transport=lambda _url, _timeout: b"<html>no workbook</html>")


if __name__ == "__main__":
    unittest.main()
