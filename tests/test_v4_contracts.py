from __future__ import annotations

import pytest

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
        AllocationAssumption("balanced", "derived", "neutral allocation", 30000.0, 29999.0, 0.0)


def test_state_only_site_mapping_is_rejected() -> None:
    with pytest.raises(V4ContractError, match="unresolved site"):
        CompanySite("site-1", "Example", "TX", None, "announced", "v4:company", "state", "unresolved", ba_code="ERCO")
