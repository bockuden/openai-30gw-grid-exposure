from datetime import UTC, datetime
import unittest

from grid_stress_test.contracts.enums import GeneratorStatus, PjmMembership, Technology
from grid_stress_test.contracts.models import GeneratorRecord
from grid_stress_test.models.firm_capacity import CapacityCredit, FirmCapacityInput, assess_project_realization, build_capacity_ledger


SOURCE_URL = "https://example.test/pjm-elcc"


def record(status: GeneratorStatus, *, manifest: str, planned: datetime | None = None, operating: datetime | None = None) -> GeneratorRecord:
    return GeneratorRecord(
        source_manifest_id=manifest, source_vintage_date=datetime(2025, 1, 1, tzinfo=UTC), report_year=2025,
        plant_id_eia=1, generator_id="A", generator_status=status, technology=Technology.SOLAR, nameplate_mw=100.0,
        pjm_membership=PjmMembership.INCLUDED, membership_evidence="fixture", planned_operating_date=planned,
        operating_date=operating,
    )


class FirmCapacityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.credit = CapacityCredit("fixed_tilt_solar", 0.10, SOURCE_URL, "2026/2027", "2026/2027", "PJM", "official")

    def test_capacity_ledger_reconciles_components(self) -> None:
        entries = [
            FirmCapacityInput("existing", "unit-1", "fixed_tilt_solar", 100.0, self.credit, "source-a", "explicit ICAP basis"),
            FirmCapacityInput("planned_addition", "unit-2", "fixed_tilt_solar", 50.0, self.credit, "source-b", "explicit ICAP basis"),
            FirmCapacityInput("retirement", "unit-3", "fixed_tilt_solar", 20.0, self.credit, "source-c", "explicit ICAP basis"),
            FirmCapacityInput("import_support", "imports", "imports", 3.0, None, None, "sensitivity only"),
        ]
        ledger = build_capacity_ledger(entries)
        self.assertEqual(16.0, ledger.firm_capacity_mw)

    def test_generator_entry_rejects_missing_credit(self) -> None:
        entry = FirmCapacityInput("existing", "unit-1", "unknown", 100.0, None, "source", "no inferred credit")
        with self.assertRaisesRegex(ValueError, "explicit CapacityCredit"):
            entry.firm_mw()

    def test_project_realization_matches_later_operating_status_and_delay(self) -> None:
        planned = record(GeneratorStatus.PROPOSED, manifest="old", planned=datetime(2025, 4, 1, tzinfo=UTC))
        later = record(GeneratorStatus.OPERATING, manifest="new", operating=datetime(2025, 8, 1, tzinfo=UTC))
        outcomes, summary = assess_project_realization([planned], [later])
        self.assertEqual("completed", outcomes[0].outcome)
        self.assertEqual(4, outcomes[0].delay_months)
        self.assertEqual(1.0, summary.completion_rate_of_observed)


if __name__ == "__main__":
    unittest.main()
