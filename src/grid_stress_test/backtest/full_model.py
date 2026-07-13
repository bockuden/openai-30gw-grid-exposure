"""Assessment contract for an end-to-end vintage-aware adequacy backtest."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Literal


@dataclass(frozen=True, slots=True)
class FullModelBacktestInput:
    cutoff_utc: datetime
    target_year: int
    predicted_peak_demand_mw: float | None
    actual_peak_demand_mw: float | None
    predicted_firm_capacity_mw: float | None
    actual_firm_capacity_mw: float | None
    reserve_margin_target: float
    demand_source_manifest_id: str | None
    capacity_source_manifest_id: str | None


@dataclass(frozen=True, slots=True)
class FullModelBacktestResult:
    status: Literal["complete", "not_assessable"]
    cutoff_utc: datetime
    target_year: int
    missing_inputs: tuple[str, ...]
    demand_error_mw: float | None
    firm_capacity_error_mw: float | None
    reserve_margin_error_pct_points: float | None
    predicted_risk_flag: bool | None
    actual_risk_flag: bool | None

    def as_dict(self) -> dict[str, object]:
        row = asdict(self)
        row["cutoff_utc"] = self.cutoff_utc.isoformat()
        return row


def evaluate_full_model_backtest(input: FullModelBacktestInput) -> FullModelBacktestResult:
    """Compare forecast and truth only if all four required MW values exist.

    Refusing to fill missing accredited capacity from EIA nameplate data is a
    deliberate anti-leakage and unit-safety guardrail.
    """

    if not 0 <= input.reserve_margin_target < 1:
        raise ValueError("reserve_margin_target must be in [0, 1)")
    fields = {
        "predicted_peak_demand_mw": input.predicted_peak_demand_mw,
        "actual_peak_demand_mw": input.actual_peak_demand_mw,
        "predicted_firm_capacity_mw": input.predicted_firm_capacity_mw,
        "actual_firm_capacity_mw": input.actual_firm_capacity_mw,
    }
    missing = tuple(name for name, value in fields.items() if value is None)
    if missing:
        return FullModelBacktestResult("not_assessable", input.cutoff_utc, input.target_year, missing, None, None, None, None, None)
    if any(value <= 0 for value in fields.values() if value is not None):
        raise ValueError("complete full-model backtests require positive MW values")
    predicted_margin = (input.predicted_firm_capacity_mw - input.predicted_peak_demand_mw) / input.predicted_peak_demand_mw
    actual_margin = (input.actual_firm_capacity_mw - input.actual_peak_demand_mw) / input.actual_peak_demand_mw
    return FullModelBacktestResult(
        "complete", input.cutoff_utc, input.target_year, (),
        input.predicted_peak_demand_mw - input.actual_peak_demand_mw,
        input.predicted_firm_capacity_mw - input.actual_firm_capacity_mw,
        (predicted_margin - actual_margin) * 100,
        predicted_margin < input.reserve_margin_target,
        actual_margin < input.reserve_margin_target,
    )
