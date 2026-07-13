"""Validation rules for canonical data contracts."""

from __future__ import annotations

from calendar import monthcalendar
from datetime import UTC, datetime, timedelta
from math import isfinite
import re
from typing import Iterable

from .enums import AssumptionClass, CapacityMeasure, GeneratorStatus, PjmMembership
from .models import AdequacyResult, GeneratorRecord, HourlyDemandRecord, ScenarioAssumption, SourceManifest

PJM_BA_CODE = "PJM"
PJM_TIMEZONE = "America/New_York"
SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")
PJM_ANALYSIS_YEARS = range(2026, 2031)


class ContractValidationError(ValueError):
    """Raised when a canonical record violates a project boundary rule."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ContractValidationError(message)


def _require_finite_nonnegative(value: float | None, field_name: str) -> None:
    if value is None:
        return
    _require(isfinite(value), f"{field_name} must be finite")
    _require(value >= 0, f"{field_name} must be non-negative")


def _require_aware(timestamp, field_name: str) -> None:
    _require(timestamp.tzinfo is not None, f"{field_name} must be timezone-aware")
    _require(timestamp.utcoffset() is not None, f"{field_name} must include a UTC offset")


def _sunday_of_month(year: int, month: int, occurrence: int) -> int:
    """Return day of month for the requested Sunday (occurrence is 1-based)."""

    weeks = monthcalendar(year, month)
    sundays = [week[6] for week in weeks if week[6] != 0]
    return sundays[occurrence - 1]


def _pjm_utc_offset(instant_utc: datetime) -> timedelta:
    """Return PJM's Eastern UTC offset using the current U.S. DST rule.

    This avoids relying on a host-installed IANA timezone database. It is a
    project-boundary validation rule, not a general-purpose timezone library.
    """

    instant_utc = instant_utc.astimezone(UTC)
    year = instant_utc.year
    dst_start_utc = datetime(year, 3, _sunday_of_month(year, 3, 2), 7, tzinfo=UTC)
    dst_end_utc = datetime(year, 11, _sunday_of_month(year, 11, 1), 6, tzinfo=UTC)
    return timedelta(hours=-4 if dst_start_utc <= instant_utc < dst_end_utc else -5)


def validate_source_manifest(record: SourceManifest) -> None:
    _require(bool(record.source_id.strip()), "source_id is required")
    _require(record.source_url.startswith("https://"), "source_url must use HTTPS")
    _require_aware(record.retrieved_at, "retrieved_at")
    if record.published_at is not None:
        _require_aware(record.published_at, "published_at")
        _require(record.published_at <= record.retrieved_at, "published_at cannot be later than retrieved_at")
    _require(bool(SHA256_PATTERN.fullmatch(record.sha256)), "sha256 must be 64 lowercase hexadecimal characters")
    _require(bool(record.geographic_scope.strip()), "geographic_scope is required")
    _require(bool(record.temporal_coverage_start) == bool(record.temporal_coverage_end), "temporal coverage requires both start and end")
    if record.temporal_coverage_start is not None and record.temporal_coverage_end is not None:
        _require_aware(record.temporal_coverage_start, "temporal_coverage_start")
        _require_aware(record.temporal_coverage_end, "temporal_coverage_end")
        _require(record.temporal_coverage_start <= record.temporal_coverage_end, "temporal coverage start must not exceed end")
    _require(bool(record.units.strip()), "units is required")
    _require(bool(record.local_path.strip()), "local_path is required")


def validate_hourly_demand_record(record: HourlyDemandRecord) -> None:
    _require(record.ba_code == PJM_BA_CODE, "MVP hourly demand records must use BA code PJM")
    _require(record.reporting_timezone == PJM_TIMEZONE, "PJM reporting_timezone must be America/New_York")
    _require_aware(record.interval_end_local, "interval_end_local")
    _require_aware(record.interval_end_utc, "interval_end_utc")
    record_offset = record.interval_end_local.utcoffset()
    expected_offset = _pjm_utc_offset(record.interval_end_utc)
    _require(
        record_offset in {expected_offset, timedelta(hours=-5)},
        "interval_end_local must use the PJM Eastern UTC offset or EIA-930's documented standard-time clock",
    )
    expected_wall_time = (record.interval_end_utc.astimezone(UTC) + record_offset).replace(tzinfo=None)
    _require(record.interval_end_local.replace(tzinfo=None) == expected_wall_time, "interval_end_local must be the PJM-local representation of interval_end_utc")
    _require_finite_nonnegative(record.demand_mw, "demand_mw")
    _require(bool(record.source_manifest_id.strip()), "source_manifest_id is required")
    _require_finite_nonnegative(record.demand_forecast_mw, "demand_forecast_mw")
    _require_finite_nonnegative(record.net_generation_mw, "net_generation_mw")
    if record.total_interchange_mw is not None:
        _require(isfinite(record.total_interchange_mw), "total_interchange_mw must be finite")


def validate_hourly_demand_records(records: Iterable[HourlyDemandRecord]) -> None:
    keys: set[tuple[str, object]] = set()
    for record in records:
        validate_hourly_demand_record(record)
        key = (record.ba_code, record.interval_end_utc.astimezone(UTC))
        _require(key not in keys, f"duplicate hourly demand key: {key}")
        keys.add(key)


def validate_generator_record(record: GeneratorRecord) -> None:
    _require(bool(record.source_manifest_id.strip()), "source_manifest_id is required")
    _require_aware(record.source_vintage_date, "source_vintage_date")
    _require(1990 <= record.report_year <= 2100, "report_year is outside supported bounds")
    _require(record.plant_id_eia > 0, "plant_id_eia must be positive")
    _require(bool(record.generator_id.strip()), "generator_id is required")
    _require(record.generator_status in GeneratorStatus, "generator_status is invalid")
    _require(record.pjm_membership in PjmMembership, "pjm_membership is invalid")
    _require(bool(record.membership_evidence.strip()), "membership_evidence is required")
    _require_finite_nonnegative(record.nameplate_mw, "nameplate_mw")
    _require_finite_nonnegative(record.summer_capability_mw, "summer_capability_mw")
    _require_finite_nonnegative(record.winter_capability_mw, "winter_capability_mw")
    for value, field_name in (
        (record.operating_date, "operating_date"),
        (record.planned_operating_date, "planned_operating_date"),
        (record.retirement_date, "retirement_date"),
    ):
        if value is not None:
            _require_aware(value, field_name)
    if record.generator_status == GeneratorStatus.PROPOSED:
        _require(record.planned_operating_date is not None, "proposed generators require planned_operating_date")
    if record.generator_status == GeneratorStatus.RETIRED:
        _require(record.retirement_date is not None, "retired generators require retirement_date")


def validate_scenario_assumption(record: ScenarioAssumption) -> None:
    _require(bool(record.scenario_id.strip()), "scenario_id is required")
    _require(bool(record.parameter_name.strip()), "parameter_name is required")
    _require(isfinite(record.value), "scenario assumption value must be finite")
    _require(bool(record.unit.strip()), "scenario assumption unit is required")
    _require(record.assumption_class in AssumptionClass, "assumption_class is invalid")
    _require(bool(record.rationale.strip()), "scenario rationale is required")
    _require(record.effective_start_year <= record.effective_end_year, "scenario effective_start_year must not exceed effective_end_year")
    _require(record.effective_start_year in PJM_ANALYSIS_YEARS, "scenario start year is outside MVP horizon")
    _require(record.effective_end_year in PJM_ANALYSIS_YEARS, "scenario end year is outside MVP horizon")
    if record.assumption_class == AssumptionClass.SENSITIVITY_ONLY:
        _require(record.source_manifest_id is None, "sensitivity-only assumptions must not claim a source manifest")
    else:
        _require(bool(record.source_manifest_id and record.source_manifest_id.strip()), "official, observed, and derived assumptions require source_manifest_id")


def validate_adequacy_result(record: AdequacyResult) -> None:
    _require(record.region_id == "PJM_RTO", "MVP adequacy results must use region_id PJM_RTO")
    _require(record.year in PJM_ANALYSIS_YEARS, "result year is outside MVP horizon")
    _require(bool(record.scenario_id.strip()), "scenario_id is required")
    _require_aware(record.source_cutoff, "source_cutoff")
    _require(record.capacity_measure == CapacityMeasure.FIRM, "adequacy results must use firm capacity")
    for value, field_name in (
        (record.projected_peak_demand_mw, "projected_peak_demand_mw"),
        (record.incremental_data_center_peak_mw, "incremental_data_center_peak_mw"),
        (record.existing_firm_capacity_mw, "existing_firm_capacity_mw"),
        (record.planned_firm_capacity_mw, "planned_firm_capacity_mw"),
        (record.retirements_mw, "retirements_mw"),
        (record.import_support_mw, "import_support_mw"),
        (record.shortage_mw, "shortage_mw"),
    ):
        _require_finite_nonnegative(value, field_name)
    _require(isfinite(record.reserve_margin_pct), "reserve_margin_pct must be finite")
    _require(isfinite(record.threshold_pct), "threshold_pct must be finite")
    _require(0 <= record.threshold_pct <= 1, "threshold_pct must be between 0 and 1")
    firm_capacity = (
        record.existing_firm_capacity_mw
        + record.planned_firm_capacity_mw
        - record.retirements_mw
        + record.import_support_mw
    )
    expected_shortage = max(0.0, record.projected_peak_demand_mw - firm_capacity)
    _require(record.shortage_mw == expected_shortage, "shortage_mw does not reconcile to capacity components")
