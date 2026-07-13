"""Deterministic, auditable resource-adequacy calculations.

The module deliberately contains no data retrieval or forecasting logic.  It
only reconciles explicitly supplied MW components so every result remains
traceable to a configuration entry or an upstream model.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Iterable

from grid_stress_test.models.firm_capacity import CapacityLedger


@dataclass(frozen=True, slots=True)
class DemandLedger:
    """Components used to create a single-year projected system peak."""

    baseline_peak_mw: float
    other_load_growth_mw: float
    data_center_increment_mw: float

    def projected_peak_mw(self) -> float:
        values = (self.baseline_peak_mw, self.other_load_growth_mw, self.data_center_increment_mw)
        if any(value < 0 for value in values):
            raise ValueError("demand components must be non-negative MW values")
        return sum(values)


@dataclass(frozen=True, slots=True)
class AdequacyResult:
    region: str
    year: int
    scenario: str
    reserve_margin_target: float
    baseline_peak_mw: float
    other_load_growth_mw: float
    data_center_increment_mw: float
    projected_peak_demand_mw: float
    existing_firm_capacity_mw: float
    planned_firm_capacity_mw: float
    retirements_firm_mw: float
    import_support_mw: float
    firm_capacity_mw: float
    reserve_margin_pct: float
    shortage_mw: float
    risk_flag: bool

    def as_dict(self) -> dict[str, object]:
        return asdict(self)


def calculate_adequacy(
    *,
    region: str,
    year: int,
    scenario: str,
    reserve_margin_target: float,
    demand: DemandLedger,
    capacity: CapacityLedger,
) -> AdequacyResult:
    """Calculate reserve margin and shortfall relative to a declared target.

    ``shortage_mw`` is the MW needed to reach the configured reserve-margin
    target, rather than a claim of unserved energy.  A negative reserve margin
    is therefore represented by a positive shortage, but a target shortfall can
    exist even when capacity still exceeds projected peak demand.
    """

    if not region.strip() or not scenario.strip():
        raise ValueError("region and scenario must be non-empty")
    if year < 2000:
        raise ValueError("year must be a four-digit planning year")
    if not 0 <= reserve_margin_target < 1:
        raise ValueError("reserve_margin_target must be in [0, 1)")

    projected_peak = demand.projected_peak_mw()
    if projected_peak <= 0:
        raise ValueError("projected peak demand must be positive")
    if capacity.firm_capacity_mw < 0:
        raise ValueError("firm capacity must be non-negative")

    reserve_margin = (capacity.firm_capacity_mw - projected_peak) / projected_peak
    required_capacity = projected_peak * (1 + reserve_margin_target)
    shortage = max(0.0, required_capacity - capacity.firm_capacity_mw)
    return AdequacyResult(
        region=region,
        year=year,
        scenario=scenario,
        reserve_margin_target=reserve_margin_target,
        baseline_peak_mw=demand.baseline_peak_mw,
        other_load_growth_mw=demand.other_load_growth_mw,
        data_center_increment_mw=demand.data_center_increment_mw,
        projected_peak_demand_mw=projected_peak,
        existing_firm_capacity_mw=capacity.existing_firm_mw,
        planned_firm_capacity_mw=capacity.planned_additions_firm_mw,
        retirements_firm_mw=capacity.retirements_firm_mw,
        import_support_mw=capacity.import_support_mw,
        firm_capacity_mw=capacity.firm_capacity_mw,
        reserve_margin_pct=reserve_margin * 100,
        shortage_mw=shortage,
        risk_flag=capacity.firm_capacity_mw < required_capacity,
    )


def calculate_study(cases: Iterable[tuple[str, int, str, float, DemandLedger, CapacityLedger]]) -> list[AdequacyResult]:
    """Evaluate cases in a stable region/year/scenario order."""

    results = [
        calculate_adequacy(
            region=region, year=year, scenario=scenario, reserve_margin_target=target,
            demand=demand, capacity=capacity,
        )
        for region, year, scenario, target, demand, capacity in cases
    ]
    return sorted(results, key=lambda row: (row.region, row.year, row.scenario))
