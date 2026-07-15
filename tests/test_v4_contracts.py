from __future__ import annotations

import json
from pathlib import Path
import shutil
from unittest.mock import patch
from uuid import uuid4

import pytest

from grid_stress_test.acquisition import DownloadResponse, acquire_snapshot, verify_snapshot
from grid_stress_test.contracts.v4 import (
    AllocationAssumption,
    BaYearExposure,
    CompanySite,
    V4ContractError,
    validate_v4_contract_files,
    validate_v4_unit,
)


def test_phase1_v4_contract_bundle_is_valid() -> None:
    validate_v4_contract_files()


def test_cross_version_result_is_rejected() -> None:
    with pytest.raises(V4ContractError, match="cross-version"):
        BaYearExposure("MISO", 2030, "candidate", "not_assessable", ("v4:artifact",), "v3")


def test_state_aggregate_cannot_be_presented_as_ba_result() -> None:
    with pytest.raises(V4ContractError, match="balancing authority"):
        BaYearExposure("state", 2030, "candidate", "not_assessable", ("v4:artifact",), "v4", geography_level="state")


def test_unknown_or_wrong_unit_is_rejected() -> None:
    with pytest.raises(V4ContractError, match="unknown or prohibited"):
        validate_v4_unit("MW UCAP")


def test_unallocated_residual_bucket_is_required_and_reconciled() -> None:
    with pytest.raises(V4ContractError, match="residual bucket"):
        AllocationAssumption(
            scenario_id="balanced",
            classification="derived",
            allocation_rule="neutral allocation",
            target_year=2030,
            peak_coincidence_factor=1.0,
            total_target_mw=30000.0,
            allocated_mw=29999.0,
            unallocated_or_geographically_unknown_mw=0.0,
        )


def test_state_only_site_mapping_is_rejected() -> None:
    with pytest.raises(V4ContractError, match="unresolved site"):
        CompanySite("site-1", "Example", "TX", None, "announced", "v4:company", "state", "unresolved", ba_code="ERCO")


def test_v4_acquisition_downloads_required_sources_and_excludes_exceptions() -> None:
    root = Path("data/cache") / f"v4-acquisition-test-{uuid4().hex}"
    root.mkdir(parents=True)
    registry = json.loads(Path("configs/v4_source_registry.json").read_text(encoding="utf-8"))
    targets = json.loads(Path("configs/v4_acquisition_targets.json").read_text(encoding="utf-8"))
    registry_path = root / "registry.json"
    targets_path = root / "targets.json"
    registry_path.write_text(json.dumps(registry), encoding="utf-8")
    targets_path.write_text(json.dumps(targets), encoding="utf-8")

    def fake_transport(url: str, _timeout: float) -> DownloadResponse:
        if url.endswith(".xlsx"):
            return DownloadResponse(b"PK\x03\x04fixture", url, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        return DownloadResponse(b'{"html":"official statement"}', url, "application/json")

    try:
        with patch(
            "grid_stress_test.acquisition._download_eia930",
            return_value=DownloadResponse(b'{"response":{"data":[]}}', "https://api.eia.gov/v2/electricity/rto/region-data/data/", "application/json"),
        ):
            index = acquire_snapshot(
                "v4-2026-07-14-contract-test",
                registry_path=registry_path,
                targets_path=targets_path,
                output_root=root / "snapshots",
                cache_root=root / "cache",
                transport=fake_transport,
            )
        assert index["state"] == "complete"
        assert index["summary"]["downloaded_members"] == 87
        assert index["summary"]["excluded_non_required_artifacts"] == 2
        assert verify_snapshot(root / "snapshots" / "v4-2026-07-14-contract-test" / "snapshot-index.json")["state"] == "complete"
    finally:
        shutil.rmtree(root, ignore_errors=True)
