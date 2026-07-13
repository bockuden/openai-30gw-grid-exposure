"""Leakage-safe generator-project realization backtests across source vintages."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
import json
from pathlib import Path
from typing import Iterable

from grid_stress_test.contracts.enums import PjmMembership
from grid_stress_test.contracts.models import GeneratorRecord
from grid_stress_test.models.firm_capacity import ProjectOutcome, ProjectRealizationSummary, assess_project_realization


@dataclass(frozen=True, slots=True)
class SupplyBacktestResult:
    cutoff_utc: datetime
    target_vintage_utc: datetime
    source_manifest_id: str
    outcome_manifest_id: str
    membership_scope: str
    assumed_completion_rate: float | None
    assumed_delay_months: float | None
    summary: ProjectRealizationSummary
    completion_rate_error: float | None
    delay_months_error: float | None
    leakage_free: bool

    def as_dict(self) -> dict[str, object]:
        row = asdict(self)
        row["cutoff_utc"] = self.cutoff_utc.isoformat()
        row["target_vintage_utc"] = self.target_vintage_utc.isoformat()
        return row


def run_supply_backtest(
    planned_vintage: Iterable[GeneratorRecord],
    later_vintage: Iterable[GeneratorRecord],
    *,
    cutoff_utc: datetime,
    pjm_only: bool = True,
    assumed_completion_rate: float | None = None,
    assumed_delay_months: float | None = None,
) -> tuple[SupplyBacktestResult, list[ProjectOutcome]]:
    """Evaluate what a declared earlier generator vintage knew about projects.

    The planned vintage must be available by the cutoff. The later vintage is
    used only as outcome truth, never as an input to the prediction.
    """

    planned = _scope(planned_vintage, pjm_only)
    later = _scope(later_vintage, pjm_only)
    if not planned or not later:
        raise ValueError("both source and outcome vintages must contain scoped records")
    source_dates = {record.source_vintage_date for record in planned}
    outcome_dates = {record.source_vintage_date for record in later}
    source_ids = {record.source_manifest_id for record in planned}
    outcome_ids = {record.source_manifest_id for record in later}
    if len(source_dates) != 1 or len(outcome_dates) != 1 or len(source_ids) != 1 or len(outcome_ids) != 1:
        raise ValueError("each backtest side must use exactly one immutable source vintage")
    source_date, outcome_date = next(iter(source_dates)), next(iter(outcome_dates))
    if source_date > cutoff_utc:
        raise ValueError("source vintage was published after the declared cutoff")
    if outcome_date <= cutoff_utc:
        raise ValueError("outcome vintage must be strictly after the declared cutoff")
    if assumed_completion_rate is not None and not 0 <= assumed_completion_rate <= 1:
        raise ValueError("assumed_completion_rate must be within [0, 1]")
    if assumed_delay_months is not None and assumed_delay_months < 0:
        raise ValueError("assumed_delay_months must be non-negative")

    outcomes, summary = assess_project_realization(planned, later)
    completion_error = None if assumed_completion_rate is None or summary.completion_rate_of_observed is None else summary.completion_rate_of_observed - assumed_completion_rate
    delay_error = None if assumed_delay_months is None or summary.mean_delay_months is None else summary.mean_delay_months - assumed_delay_months
    return SupplyBacktestResult(
        cutoff_utc=cutoff_utc, target_vintage_utc=outcome_date,
        source_manifest_id=next(iter(source_ids)), outcome_manifest_id=next(iter(outcome_ids)),
        membership_scope="PJM included records" if pjm_only else "all records",
        assumed_completion_rate=assumed_completion_rate, assumed_delay_months=assumed_delay_months,
        summary=summary, completion_rate_error=completion_error, delay_months_error=delay_error,
        leakage_free=True,
    ), outcomes


def write_supply_backtest_outputs(
    result: SupplyBacktestResult, outcomes: Iterable[ProjectOutcome], *, output_dir: Path
) -> tuple[Path, Path]:
    """Write a compact summary and row-level outcomes from one vintage pair."""

    output_dir.mkdir(parents=True, exist_ok=True)
    summary_path = output_dir / "supply_vintage_backtest_summary.json"
    outcomes_path = output_dir / "supply_vintage_backtest_outcomes.json"
    summary_path.write_text(json.dumps(result.as_dict(), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    outcomes_path.write_text(json.dumps([asdict(row) for row in outcomes], indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return summary_path, outcomes_path


def _scope(records: Iterable[GeneratorRecord], pjm_only: bool) -> tuple[GeneratorRecord, ...]:
    records = tuple(records)
    return tuple(record for record in records if not pjm_only or record.pjm_membership == PjmMembership.INCLUDED)
