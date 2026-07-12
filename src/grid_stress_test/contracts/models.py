"""Typed, source-agnostic records for the project's canonical tables."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from .enums import AssumptionClass, CapacityMeasure, GeneratorStatus, PjmMembership, Technology


@dataclass(frozen=True, slots=True)
class SourceManifest:
    """Identity and provenance for one immutable downloaded source artifact."""

    source_id: str
    source_url: str
    published_at: datetime | None
    retrieved_at: datetime
    sha256: str
    geographic_scope: str
    temporal_coverage_start: datetime | None
    temporal_coverage_end: datetime | None
    units: str
    local_path: str
    notes: str | None = None


@dataclass(frozen=True, slots=True)
class HourlyDemandRecord:
    """One EIA-930-style hour-ending demand record for a balancing authority."""

    ba_code: str
    interval_end_local: datetime
    interval_end_utc: datetime
    reporting_timezone: str
    demand_mw: float
    source_manifest_id: str
    demand_forecast_mw: float | None = None
    net_generation_mw: float | None = None
    total_interchange_mw: float | None = None


@dataclass(frozen=True, slots=True)
class GeneratorRecord:
    """One generator state as reported by an annual or monthly source vintage."""

    source_manifest_id: str
    source_vintage_date: datetime
    report_year: int
    plant_id_eia: int
    generator_id: str
    generator_status: GeneratorStatus
    technology: Technology
    nameplate_mw: float | None
    pjm_membership: PjmMembership
    membership_evidence: str
    operating_date: datetime | None = None
    planned_operating_date: datetime | None = None
    retirement_date: datetime | None = None
    summer_capability_mw: float | None = None
    winter_capability_mw: float | None = None


@dataclass(frozen=True, slots=True)
class ScenarioAssumption:
    """One sourced or sensitivity-only scalar used by a named scenario."""

    scenario_id: str
    parameter_name: str
    value: float
    unit: str
    assumption_class: AssumptionClass
    source_manifest_id: str | None
    rationale: str
    effective_start_year: int
    effective_end_year: int


@dataclass(frozen=True, slots=True)
class AdequacyResult:
    """Auditable annual scenario result; all capacity fields are MW."""

    region_id: str
    year: int
    scenario_id: str
    source_cutoff: datetime
    projected_peak_demand_mw: float
    incremental_data_center_peak_mw: float
    existing_firm_capacity_mw: float
    planned_firm_capacity_mw: float
    retirements_mw: float
    import_support_mw: float
    reserve_margin_pct: float
    shortage_mw: float
    threshold_pct: float
    capacity_measure: CapacityMeasure = CapacityMeasure.FIRM
