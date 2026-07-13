from __future__ import annotations

from datetime import UTC, datetime
import unittest

from grid_stress_test.backtest.full_model import FullModelBacktestInput, evaluate_full_model_backtest
from grid_stress_test.backtest.supply import run_supply_backtest
from grid_stress_test.contracts.enums import GeneratorStatus, PjmMembership, Technology
from grid_stress_test.contracts.models import GeneratorRecord


def record(*, source_id: str, vintage: datetime, status: GeneratorStatus, operating: datetime | None = None) -> GeneratorRecord:
    return GeneratorRecord(
        source_manifest_id=source_id, source_vintage_date=vintage, report_year=vintage.year,
        plant_id_eia=1, generator_id="G1", generator_status=status, technology=Technology.NATURAL_GAS,
        nameplate_mw=100.0, pjm_membership=PjmMembership.INCLUDED, membership_evidence="fixture",
        operating_date=operating, planned_operating_date=datetime(2025, 1, 1, tzinfo=UTC),
    )


class VintageBacktestTests(unittest.TestCase):
    def test_supply_backtest_uses_later_vintage_only_as_outcome(self) -> None:
        source_date = datetime(2024, 5, 1, tzinfo=UTC)
        outcome_date = datetime(2026, 5, 1, tzinfo=UTC)
        result, outcomes = run_supply_backtest(
            [record(source_id="old", vintage=source_date, status=GeneratorStatus.PROPOSED)],
            [record(source_id="new", vintage=outcome_date, status=GeneratorStatus.OPERATING, operating=datetime(2025, 4, 1, tzinfo=UTC))],
            cutoff_utc=datetime(2024, 6, 1, tzinfo=UTC), assumed_completion_rate=0.8, assumed_delay_months=0.0,
        )
        self.assertTrue(result.leakage_free)
        self.assertEqual("completed", outcomes[0].outcome)
        self.assertAlmostEqual(0.2, result.completion_rate_error)
        self.assertEqual(3.0, result.delay_months_error)

    def test_supply_backtest_rejects_post_cutoff_source(self) -> None:
        source_date = datetime(2024, 7, 1, tzinfo=UTC)
        with self.assertRaisesRegex(ValueError, "after the declared cutoff"):
            run_supply_backtest(
                [record(source_id="old", vintage=source_date, status=GeneratorStatus.PROPOSED)],
                [record(source_id="new", vintage=datetime(2026, 5, 1, tzinfo=UTC), status=GeneratorStatus.OPERATING)],
                cutoff_utc=datetime(2024, 6, 1, tzinfo=UTC),
            )

    def test_full_model_marks_missing_accredited_capacity_not_assessable(self) -> None:
        result = evaluate_full_model_backtest(FullModelBacktestInput(
            cutoff_utc=datetime(2024, 6, 1, tzinfo=UTC), target_year=2025,
            predicted_peak_demand_mw=100.0, actual_peak_demand_mw=102.0,
            predicted_firm_capacity_mw=None, actual_firm_capacity_mw=None,
            reserve_margin_target=0.15, demand_source_manifest_id="demand", capacity_source_manifest_id=None,
        ))
        self.assertEqual("not_assessable", result.status)
        self.assertIn("actual_firm_capacity_mw", result.missing_inputs)

    def test_full_model_calculates_margin_error_when_complete(self) -> None:
        result = evaluate_full_model_backtest(FullModelBacktestInput(
            cutoff_utc=datetime(2024, 6, 1, tzinfo=UTC), target_year=2025,
            predicted_peak_demand_mw=100.0, actual_peak_demand_mw=110.0,
            predicted_firm_capacity_mw=120.0, actual_firm_capacity_mw=121.0,
            reserve_margin_target=0.15, demand_source_manifest_id="demand", capacity_source_manifest_id="capacity",
        ))
        self.assertEqual("complete", result.status)
        self.assertAlmostEqual(10.0, result.reserve_margin_error_pct_points, places=2)
