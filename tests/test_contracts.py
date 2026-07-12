from datetime import UTC, datetime, timedelta, timezone
import unittest

from grid_stress_test.contracts import (
    AdequacyResult,
    ContractValidationError,
    GeneratorRecord,
    HourlyDemandRecord,
    ScenarioAssumption,
    SourceManifest,
)
from grid_stress_test.contracts.enums import (
    AssumptionClass,
    GeneratorStatus,
    PjmMembership,
    Technology,
)
from grid_stress_test.contracts.validation import (
    validate_adequacy_result,
    validate_generator_record,
    validate_hourly_demand_records,
    validate_scenario_assumption,
    validate_source_manifest,
)


class ContractValidationTests(unittest.TestCase):
    def test_source_manifest_accepts_complete_record(self) -> None:
        record = SourceManifest(
            source_id="eia930-pjm-2025-07",
            source_url="https://example.gov/eia930.csv",
            published_at=datetime(2025, 7, 2, tzinfo=UTC),
            retrieved_at=datetime(2025, 7, 3, tzinfo=UTC),
            sha256="a" * 64,
            geographic_scope="PJM balancing authority",
            temporal_coverage_start=datetime(2025, 7, 1, tzinfo=UTC),
            temporal_coverage_end=datetime(2025, 7, 1, 23, tzinfo=UTC),
            units="MW",
            local_path="data/raw/eia930.csv",
        )
        validate_source_manifest(record)

    def test_duplicate_hourly_demand_records_fail(self) -> None:
        utc_hour = datetime(2025, 7, 1, 5, tzinfo=UTC)
        record = HourlyDemandRecord(
            ba_code="PJM",
            interval_end_local=utc_hour.astimezone(timezone(timedelta(hours=-4))),
            interval_end_utc=utc_hour,
            reporting_timezone="America/New_York",
            demand_mw=50_000.0,
            source_manifest_id="eia930-pjm-2025-07",
        )
        with self.assertRaisesRegex(ContractValidationError, "duplicate hourly demand key"):
            validate_hourly_demand_records([record, record])

    def test_local_timestamp_must_represent_pjm_time(self) -> None:
        utc_hour = datetime(2025, 7, 1, 5, tzinfo=UTC)
        record = HourlyDemandRecord(
            ba_code="PJM",
            interval_end_local=utc_hour,
            interval_end_utc=utc_hour,
            reporting_timezone="America/New_York",
            demand_mw=50_000.0,
            source_manifest_id="eia930-pjm-2025-07",
        )
        with self.assertRaisesRegex(ContractValidationError, "PJM Eastern UTC offset"):
            validate_hourly_demand_records([record])

    def test_proposed_generator_requires_planned_date(self) -> None:
        record = GeneratorRecord(
            source_manifest_id="eia860m-2025-07",
            source_vintage_date=datetime(2025, 7, 31, tzinfo=UTC),
            report_year=2025,
            plant_id_eia=123,
            generator_id="G1",
            generator_status=GeneratorStatus.PROPOSED,
            technology=Technology.SOLAR,
            nameplate_mw=100.0,
            pjm_membership=PjmMembership.UNRESOLVED,
            membership_evidence="Awaiting documented BA mapping",
        )
        with self.assertRaisesRegex(ContractValidationError, "planned_operating_date"):
            validate_generator_record(record)

    def test_sourced_assumption_requires_manifest(self) -> None:
        record = ScenarioAssumption(
            scenario_id="base",
            parameter_name="incremental_data_center_peak_mw",
            value=100.0,
            unit="MW",
            assumption_class=AssumptionClass.OFFICIAL,
            source_manifest_id=None,
            rationale="Published forecast",
            effective_start_year=2026,
            effective_end_year=2026,
        )
        with self.assertRaisesRegex(ContractValidationError, "require source_manifest_id"):
            validate_scenario_assumption(record)

    def test_adequacy_shortfall_must_reconcile(self) -> None:
        record = AdequacyResult(
            region_id="PJM_RTO",
            year=2026,
            scenario_id="base",
            source_cutoff=datetime(2025, 12, 31, tzinfo=UTC),
            projected_peak_demand_mw=100.0,
            incremental_data_center_peak_mw=5.0,
            existing_firm_capacity_mw=70.0,
            planned_firm_capacity_mw=20.0,
            retirements_mw=0.0,
            import_support_mw=0.0,
            reserve_margin_pct=-0.1,
            shortage_mw=5.0,
            threshold_pct=0.15,
        )
        with self.assertRaisesRegex(ContractValidationError, "shortage_mw does not reconcile"):
            validate_adequacy_result(record)


if __name__ == "__main__":
    unittest.main()
