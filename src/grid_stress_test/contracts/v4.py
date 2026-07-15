"""Strict, versioned data contracts for the V4 BA-level exposure screen."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime
from math import isclose, isfinite
from pathlib import Path
from typing import Literal


DEFAULT_DATA_CONTRACTS_PATH = Path("configs/v4_data_contracts.json")
DEFAULT_QUARANTINE_PATH = Path("configs/v4_quarantine.json")
V4_VERSION = "v4"
V4_SNAPSHOT_ID_RE = re.compile(r"^v4-[0-9]{4}-[0-9]{2}-[0-9]{2}(?:-[A-Za-z0-9._-]+)?$")


class V4ContractError(ValueError):
    """Raised when data cannot be a valid V4 input or result."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise V4ContractError(message)


def _finite_nonnegative(value: float, field: str) -> None:
    _require(isfinite(value) and value >= 0, f"{field} must be a finite non-negative number")


def _valid_ba_code(ba_code: str) -> None:
    _require(bool(ba_code.strip()), "ba_code is required for a BA-level record")
    _require(ba_code.strip().lower() not in {"state", "county", "usa", "us"}, "result geography must be a balancing authority")


def validate_v4_unit(unit: str, *, quarantine_path: Path = DEFAULT_QUARANTINE_PATH) -> None:
    """Reject a measure unit that is outside the explicit V4 unit contract."""
    quarantine = json.loads(Path(quarantine_path).read_text(encoding="utf-8"))
    _require(unit in quarantine.get("allowed_units", []), f"unknown or prohibited V4 unit: {unit}")


@dataclass(frozen=True, slots=True)
class CompanyCapacityTarget:
    company: str
    target_year: int
    compute_mw: float
    scope: str
    classification: Literal["company_target"]
    source_manifest_id: str
    source_confidence: str

    def __post_init__(self) -> None:
        _require(bool(self.company.strip()), "company is required")
        _require(self.target_year >= 2026, "target_year must be a forward year")
        _finite_nonnegative(self.compute_mw, "compute_mw")
        _require(self.compute_mw > 0, "compute_mw must be positive")
        _require(self.classification == "company_target", "unknown company target classification")
        _require(bool(self.scope.strip()) and bool(self.source_manifest_id.strip()), "scope and source_manifest_id are required")


@dataclass(frozen=True, slots=True)
class CompanySite:
    site_id: str
    site_name: str
    state: str | None
    county: str | None
    lifecycle_status: Literal["announced", "under_construction", "operating", "unknown"]
    source_manifest_id: str
    location_precision: Literal["state", "county", "site", "unknown"]
    ba_mapping_status: Literal["mapped", "unresolved", "not_attempted"]
    ba_code: str | None = None
    ba_mapping_source_manifest_id: str | None = None

    def __post_init__(self) -> None:
        _require(bool(self.site_id.strip()) and bool(self.site_name.strip()), "site_id and site_name are required")
        _require(bool(self.source_manifest_id.strip()), "source_manifest_id is required")
        if self.ba_mapping_status == "mapped":
            _require(self.ba_code is not None and self.ba_mapping_source_manifest_id is not None, "mapped site requires BA code and mapping evidence")
            _valid_ba_code(self.ba_code)
        else:
            _require(self.ba_code is None and self.ba_mapping_source_manifest_id is None, "unresolved site must not carry a guessed BA mapping")


@dataclass(frozen=True, slots=True)
class BaHourlyBalance:
    ba_code: str
    interval_end: datetime
    reporting_timezone: str
    demand_mw: float
    net_generation_mw: float | None
    total_interchange_mw: float | None
    source_manifest_id: str
    source_revision: str
    geography_level: Literal["balancing_authority"] = "balancing_authority"

    def __post_init__(self) -> None:
        _valid_ba_code(self.ba_code)
        _require(self.geography_level == "balancing_authority", "hourly balance must be BA-level")
        _finite_nonnegative(self.demand_mw, "demand_mw")
        for value, field in ((self.net_generation_mw, "net_generation_mw"), (self.total_interchange_mw, "total_interchange_mw")):
            if value is not None:
                _require(isfinite(value), f"{field} must be finite when present")
        _require(bool(self.reporting_timezone.strip()) and bool(self.source_manifest_id.strip()), "timezone and source lineage are required")


@dataclass(frozen=True, slots=True)
class GeneratorVintage:
    plant_id_eia: int
    generator_id: str
    ba_code: str | None
    state: str | None
    generator_status: str
    nameplate_mw: float | None
    source_manifest_id: str
    source_vintage: str
    planned_operating_date: datetime | None = None
    retirement_date: datetime | None = None
    summer_capability_mw: float | None = None
    winter_capability_mw: float | None = None

    def __post_init__(self) -> None:
        _require(self.plant_id_eia > 0 and bool(self.generator_id.strip()), "plant_id_eia and generator_id are required")
        _require(bool(self.generator_status.strip()) and bool(self.source_manifest_id.strip()) and bool(self.source_vintage.strip()), "generator status and lineage are required")
        if self.ba_code is not None:
            _valid_ba_code(self.ba_code)
        for value, field in ((self.nameplate_mw, "nameplate_mw"), (self.summer_capability_mw, "summer_capability_mw"), (self.winter_capability_mw, "winter_capability_mw")):
            if value is not None:
                _finite_nonnegative(value, field)


@dataclass(frozen=True, slots=True)
class AllocationAssumption:
    scenario_id: str
    classification: Literal["source", "derived", "sensitivity_only"]
    allocation_rule: str
    target_year: int
    peak_coincidence_factor: float
    total_target_mw: float
    allocated_mw: float
    unallocated_or_geographically_unknown_mw: float
    source_manifest_id: str | None = None

    def __post_init__(self) -> None:
        _require(bool(self.scenario_id.strip()) and bool(self.allocation_rule.strip()), "scenario_id and allocation_rule are required")
        _require(self.target_year == 2030, "V4 allocation target_year must be 2030")
        _require(
            isfinite(self.peak_coincidence_factor) and 0 < self.peak_coincidence_factor <= 1,
            "peak_coincidence_factor must be in (0, 1]",
        )
        for value, field in ((self.total_target_mw, "total_target_mw"), (self.allocated_mw, "allocated_mw"), (self.unallocated_or_geographically_unknown_mw, "unallocated_or_geographically_unknown_mw")):
            _finite_nonnegative(value, field)
        _require(isclose(self.allocated_mw + self.unallocated_or_geographically_unknown_mw, self.total_target_mw, abs_tol=1e-6), "allocation must reconcile including the unallocated residual bucket")
        if self.classification == "source":
            _require(self.source_manifest_id is not None, "source allocation requires source lineage")


@dataclass(frozen=True, slots=True)
class BaYearExposure:
    ba_code: str
    year: int
    scenario_id: str
    status: Literal["assessable", "not_assessable"]
    source_manifest_ids: tuple[str, ...]
    config_version: str
    peak_demand_mw: float | None = None
    incremental_load_mw: float | None = None
    observed_generation_reference_mw: float | None = None
    planned_nameplate_delta_mw: float | None = None
    import_dependence_pct: float | None = None
    geography_level: Literal["balancing_authority"] = "balancing_authority"

    def __post_init__(self) -> None:
        _valid_ba_code(self.ba_code)
        _require(self.geography_level == "balancing_authority", "exposure result must be BA-level, never a state aggregate")
        _require(self.year >= 2019 and bool(self.scenario_id.strip()), "year and scenario_id are required")
        _require(self.config_version == V4_VERSION, "cross-version result input is rejected")
        _require(bool(self.source_manifest_ids) and all(value.strip() for value in self.source_manifest_ids), "V4 result requires source manifest lineage")
        for value, field in ((self.peak_demand_mw, "peak_demand_mw"), (self.incremental_load_mw, "incremental_load_mw"), (self.observed_generation_reference_mw, "observed_generation_reference_mw"), (self.planned_nameplate_delta_mw, "planned_nameplate_delta_mw")):
            if value is not None:
                _require(isfinite(value), f"{field} must be finite when present")
        if self.import_dependence_pct is not None:
            _require(isfinite(self.import_dependence_pct) and 0 <= self.import_dependence_pct <= 100, "import_dependence_pct must be in [0, 100]")


def validate_v4_contract_files(*, data_contracts_path: Path = DEFAULT_DATA_CONTRACTS_PATH, quarantine_path: Path = DEFAULT_QUARANTINE_PATH) -> None:
    """Validate static V4 contracts before any snapshot is acquired."""
    contracts = json.loads(Path(data_contracts_path).read_text(encoding="utf-8"))
    quarantine = json.loads(Path(quarantine_path).read_text(encoding="utf-8"))
    _require(contracts.get("study_version") == V4_VERSION, "contract bundle must be V4")
    _require(contracts.get("contract_bundle_id") == quarantine.get("active_contract_bundle_id"), "contract bundle and quarantine policy differ")
    _require(contracts.get("result_geography") == "balancing_authority", "V4 result geography must be balancing_authority")
    required = {"company_capacity_target", "company_site", "ba_hourly_balance", "generator_vintage", "allocation_assumption", "ba_year_exposure"}
    _require(required <= set(contracts.get("contracts", {})), "V4 normalized table contracts are incomplete")
    _require(quarantine.get("policy", {}).get("unallocated_bucket_required_for_every_scenario") is True, "V4 quarantine must require an unallocated residual bucket")
    _require("MW nameplate" in quarantine.get("allowed_units", []), "V4 unit contract must preserve nameplate separately")
    _require("firm capacity" not in quarantine.get("allowed_units", []), "firm capacity is not a V4 measure")


def validate_v4_registry_and_targets(registry: dict, targets: dict, *, snapshot_id: str | None = None) -> None:
    """Validate V4 acquisition inputs before any network request is made."""
    validate_v4_contract_files()
    _require(str(registry.get("registry_id", "")).startswith("v4-"), "V4 acquisition requires a V4 registry")
    _require(targets.get("registry_id") == registry.get("registry_id"), "V4 acquisition targets do not match the registry")
    if snapshot_id is not None:
        _require(V4_SNAPSHOT_ID_RE.fullmatch(snapshot_id) is not None, "V4 snapshot_id must match v4-YYYY-MM-DD")
    artifact_ids = [str(artifact.get("id", "")) for artifact in registry.get("artifacts", [])]
    _require(bool(artifact_ids) and len(artifact_ids) == len(set(artifact_ids)), "V4 artifact IDs must be present and unique")
    required_ids = {artifact["id"] for artifact in registry["artifacts"] if artifact.get("requirement") == "required"}
    _require(required_ids == set(targets.get("artifacts", {})), "V4 targets must cover exactly the required automatic artifacts")
    for artifact in registry["artifacts"]:
        _require(artifact.get("requirement") in {"required", "context_only", "manual_exception"}, "unknown V4 requirement level")
        if artifact.get("requirement") != "required":
            continue
        _require(artifact.get("availability", "").startswith("automatically_accessible"), "required V4 artifact is not automatically accessible")
        specification = targets["artifacts"][artifact["id"]]
        members = specification.get("targets", [])
        _require(bool(members), f"required V4 artifact has no target: {artifact['id']}")
        for member in members:
            _require(str(member.get("url", "")).startswith("https://"), "V4 target must use HTTPS")


def validate_v4_snapshot_index(index: dict) -> None:
    """Validate V4's required/exception boundary after offline verification."""
    _require(str(index.get("registry_id", "")).startswith("v4-"), "V4 snapshot registry_id is required")
    _require(V4_SNAPSHOT_ID_RE.fullmatch(str(index.get("snapshot_id", ""))) is not None, "V4 snapshot_id must match v4-YYYY-MM-DD")
    for artifact in index.get("artifacts", []):
        if artifact.get("requirement") == "required":
            _require(artifact.get("availability") == "downloaded", "a required V4 artifact was not downloaded")
        else:
            _require(artifact.get("availability") == "excluded", "non-required V4 artifact must remain outside automatic acquisition")
