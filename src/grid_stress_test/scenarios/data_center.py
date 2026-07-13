"""Validation for transparent data-center coincident-peak scenario paths."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Mapping


class ScenarioValidationError(ValueError):
    """Raised when a data-center peak scenario is incomplete or incoherent."""


@dataclass(frozen=True, slots=True)
class DataCenterPeakScenario:
    scenario_id: str
    incremental_coincident_peak_mw_by_year: Mapping[int, float]
    classification: str
    source_url: str | None
    source_vintage: str | None
    rationale: str
    is_large_load_proxy: bool


def validate_data_center_scenarios(
    scenarios: Iterable[DataCenterPeakScenario], *, years: tuple[int, ...] = (2026, 2027, 2028, 2029, 2030)
) -> None:
    """Require comparable low/base/high peak paths without energy-unit shortcuts."""

    by_id = {scenario.scenario_id: scenario for scenario in scenarios}
    if set(by_id) != {"low", "base", "high"}:
        raise ScenarioValidationError("scenarios must contain exactly low, base, and high")
    for scenario in by_id.values():
        if tuple(scenario.incremental_coincident_peak_mw_by_year) != years:
            raise ScenarioValidationError(f"{scenario.scenario_id} must define exactly the configured years in order")
        values = list(scenario.incremental_coincident_peak_mw_by_year.values())
        if any(value < 0 for value in values):
            raise ScenarioValidationError(f"{scenario.scenario_id} contains negative peak MW")
        if any(later < earlier for earlier, later in zip(values, values[1:])):
            raise ScenarioValidationError(f"{scenario.scenario_id} must be cumulative and non-decreasing")
        if not scenario.rationale.strip():
            raise ScenarioValidationError(f"{scenario.scenario_id} requires rationale")
        if scenario.classification != "sensitivity_only" and not (scenario.source_url and scenario.source_url.startswith("https://")):
            raise ScenarioValidationError(f"{scenario.scenario_id} requires an HTTPS source unless sensitivity_only")
    for year in years:
        low = by_id["low"].incremental_coincident_peak_mw_by_year[year]
        base = by_id["base"].incremental_coincident_peak_mw_by_year[year]
        high = by_id["high"].incremental_coincident_peak_mw_by_year[year]
        if not low <= base <= high:
            raise ScenarioValidationError(f"scenario paths must satisfy low <= base <= high for {year}")


def derived_incremental_path(total_adjustment_mw_by_year: Mapping[int, float], *, anchor_year: int) -> dict[int, float]:
    """Express an official total-adjustment series as incremental peak MW from one anchor."""

    if anchor_year not in total_adjustment_mw_by_year:
        raise ScenarioValidationError("anchor year is missing from total adjustment series")
    anchor = total_adjustment_mw_by_year[anchor_year]
    result = {year: value - anchor for year, value in total_adjustment_mw_by_year.items()}
    if any(value < 0 for value in result.values()):
        raise ScenarioValidationError("total adjustments before anchor cannot become negative incremental peak")
    return result
