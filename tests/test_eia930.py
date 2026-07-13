from datetime import UTC, datetime
import json
from pathlib import Path
import unittest
from urllib.error import URLError
from urllib.parse import parse_qs, urlparse
from uuid import uuid4

from grid_stress_test.ingestion.eia930 import (
    Eia930Client,
    Eia930NormalizationError,
    _read_dotenv_value,
    assess_eia930_quality,
    ingest_pjm_eia930,
    normalize_eia930_payload,
)


FIXTURE_PATH = Path(__file__).parent / "fixtures" / "eia930" / "pjm_three_hours.json"


class StaticClient:
    def __init__(self, payload):
        self.payload = payload

    def fetch_region_data(self, **_kwargs):
        return self.payload


class Eia930Tests(unittest.TestCase):
    def setUp(self) -> None:
        self.payload = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))

    def test_normalizes_hour_ending_energy_to_canonical_mw(self) -> None:
        records = normalize_eia930_payload(self.payload, source_manifest_id="fixture")
        self.assertEqual(3, len(records))
        self.assertEqual(94_357.0, records[0].demand_mw)
        self.assertEqual(datetime(2025, 1, 1, 5, tzinfo=UTC), records[0].interval_end_utc)
        self.assertEqual("America/New_York", records[0].reporting_timezone)

    def test_fall_dst_duplicate_hour_maps_to_two_utc_instants(self) -> None:
        payload = {
            "response": {
                "data": [
                    {"period": "2025-11-02T01", "respondent": "PJM", "type": "D", "value": "100", "value-units": "megawatthours"},
                    {"period": "2025-11-02T01", "respondent": "PJM", "type": "D", "value": "101", "value-units": "megawatthours"},
                ]
            }
        }
        records = normalize_eia930_payload(payload, source_manifest_id="fixture")
        self.assertEqual(
            [datetime(2025, 11, 2, 5, tzinfo=UTC), datetime(2025, 11, 2, 6, tzinfo=UTC)],
            [record.interval_end_utc for record in records],
        )
        report = assess_eia930_quality(payload["response"]["data"], records)
        self.assertEqual(1, report.duplicate_local_period_count)

    def test_unsupported_units_fail_loudly(self) -> None:
        payload = {
            "response": {
                "data": [
                    {"period": "2025-01-01T00", "respondent": "PJM", "type": "D", "value": "1", "value-units": "MW"}
                ]
            }
        }
        with self.assertRaisesRegex(Eia930NormalizationError, "unsupported units"):
            normalize_eia930_payload(payload, source_manifest_id="fixture")

    def test_missing_optional_value_is_none_but_demand_remains_required(self) -> None:
        payload = {
            "response": {
                "data": [
                    {"period": "2025-01-01T00", "respondent": "PJM", "type": "D", "value": "100", "value-units": "megawatthours"},
                    {"period": "2025-01-01T00", "respondent": "PJM", "type": "DF", "value": "NA", "value-units": "megawatthours"},
                ]
            }
        }
        record = normalize_eia930_payload(payload, source_manifest_id="fixture")[0]
        self.assertIsNone(record.demand_forecast_mw)

    def test_ingestion_caches_sanitized_payload_and_writes_manifest(self) -> None:
        cache_root = Path("data/cache") / f"eia930-test-{uuid4().hex}" / "raw" / "eia930"
        result = ingest_pjm_eia930(
            start="2025-01-01T00",
            end="2025-01-01T02",
            cache_root=cache_root,
            client=StaticClient(self.payload),
        )
        cached_payload = json.loads(result.raw_path.read_text(encoding="utf-8"))
        self.assertNotIn("api_key", cached_payload["request"]["params"])
        manifest = json.loads(result.manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(result.manifest.sha256, manifest["sha256"])
        quality = json.loads(result.quality_report_path.read_text(encoding="utf-8"))
        self.assertEqual(3, quality["normalized_hour_count"])
        self.assertEqual(0, quality["prior_revision_count"])

        changed_payload = json.loads(json.dumps(self.payload))
        changed_payload["response"]["data"][0]["value"] = "94358"
        changed_result = ingest_pjm_eia930(
            start="2025-01-01T00",
            end="2025-01-01T02",
            cache_root=cache_root,
            client=StaticClient(changed_payload),
        )
        changed_quality = json.loads(changed_result.quality_report_path.read_text(encoding="utf-8"))
        self.assertEqual(1, changed_quality["prior_revision_count"])

    def test_client_paginates_and_removes_echoed_api_key(self) -> None:
        calls = []

        def transport(url, _timeout):
            calls.append(url)
            query = parse_qs(urlparse(url).query)
            offset = int(query["offset"][0])
            row = {
                "period": f"2025-01-01T0{offset}",
                "respondent": "PJM",
                "type": "D",
                "value": str(offset + 1),
                "value-units": "megawatthours",
            }
            return json.dumps({
                "response": {"total": "2", "data": [row]},
                "request": {"params": {"api_key": "private-key"}},
            }).encode("utf-8")

        client = Eia930Client("private-key", page_length=1, transport=transport)
        payload = client.fetch_region_data(start="2025-01-01T00", end="2025-01-01T01")
        self.assertEqual(2, len(calls))
        self.assertEqual(2, len(payload["response"]["data"]))
        self.assertNotIn("api_key", payload["request"]["params"])

    def test_quality_report_identifies_missing_internal_hour(self) -> None:
        payload = {
            "response": {
                "data": [
                    {"period": "2025-01-01T00", "respondent": "PJM", "type": "D", "value": "100", "value-units": "megawatthours"},
                    {"period": "2025-01-01T02", "respondent": "PJM", "type": "D", "value": "102", "value-units": "megawatthours"},
                ]
            }
        }
        records = normalize_eia930_payload(payload, source_manifest_id="fixture")
        report = assess_eia930_quality(payload["response"]["data"], records)
        self.assertEqual(1, report.missing_interval_count)

    def test_dotenv_reader_reads_local_key_without_environment_dependency(self) -> None:
        value = _read_dotenv_value("EIA_API_KEY", FIXTURE_PATH.parent / "sample.env")
        self.assertEqual("fixture-key", value)

    def test_demand_series_cannot_be_omitted(self) -> None:
        with self.assertRaisesRegex(Eia930NormalizationError, "include required demand series D"):
            ingest_pjm_eia930(
                start="2025-01-01T00", end="2025-01-01T02", client=StaticClient(self.payload), data_types=("DF",)
            )


if __name__ == "__main__":
    unittest.main()
