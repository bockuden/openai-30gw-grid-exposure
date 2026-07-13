from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
import unittest
from uuid import uuid4

from grid_stress_test.contracts.enums import GeneratorStatus, PjmMembership, Technology
from grid_stress_test.contracts.models import GeneratorRecord, HourlyDemandRecord, SourceManifest
from grid_stress_test.storage.sqlite import load_generator_records, load_hourly_demand_records, store_generator_vintage, store_hourly_demand_vintage


class SqliteStorageTests(unittest.TestCase):
    def test_stores_and_loads_one_explicit_source_vintage(self) -> None:
        source_id = f"fixture-{uuid4().hex}"
        manifest = SourceManifest(
            source_id=source_id,
            source_url="https://example.test/eia930",
            published_at=None,
            retrieved_at=datetime(2025, 1, 3, tzinfo=UTC),
            sha256="a" * 64,
            geographic_scope="PJM balancing authority",
            temporal_coverage_start=datetime(2025, 1, 1, 5, tzinfo=UTC),
            temporal_coverage_end=datetime(2025, 1, 1, 6, tzinfo=UTC),
            units="MW",
            local_path="data/raw/fixture.json",
        )
        records = [
            HourlyDemandRecord(
                ba_code="PJM",
                interval_end_local=datetime(2025, 1, 1, hour, tzinfo=timezone(timedelta(hours=-5))),
                interval_end_utc=datetime(2025, 1, 1, hour + 5, tzinfo=UTC),
                reporting_timezone="America/New_York",
                demand_mw=float(hour),
                source_manifest_id=source_id,
            )
            for hour in (0, 1)
        ]
        path = Path("data/cache") / f"sqlite-storage-test-{uuid4().hex}.sqlite"
        store_hourly_demand_vintage(manifest, records, path=path)
        restored = load_hourly_demand_records(source_manifest_id=source_id, path=path)
        self.assertEqual(records, restored)

    def test_stores_and_loads_generator_vintage(self) -> None:
        source_id = f"generator-fixture-{uuid4().hex}"
        manifest = SourceManifest(
            source_id=source_id, source_url="https://example.test/eia860m", published_at=datetime(2025, 5, 1, tzinfo=UTC),
            retrieved_at=datetime(2025, 5, 2, tzinfo=UTC), sha256="b" * 64, geographic_scope="United States",
            temporal_coverage_start=None, temporal_coverage_end=None, units="mixed", local_path="data/raw/fixture.xlsx",
        )
        records = [GeneratorRecord(
            source_manifest_id=source_id, source_vintage_date=datetime(2025, 5, 1, tzinfo=UTC), report_year=2025,
            plant_id_eia=123, generator_id="A", generator_status=GeneratorStatus.PROPOSED, technology=Technology.SOLAR,
            nameplate_mw=10.0, summer_capability_mw=9.0, winter_capability_mw=9.0,
            pjm_membership=PjmMembership.INCLUDED, membership_evidence="fixture", planned_operating_date=datetime(2026, 1, 1, tzinfo=UTC),
        )]
        path = Path("data/cache") / f"sqlite-generator-test-{uuid4().hex}.sqlite"
        store_generator_vintage(manifest, records, path=path)
        self.assertEqual(records, load_generator_records(source_manifest_id=source_id, path=path))


if __name__ == "__main__":
    unittest.main()
