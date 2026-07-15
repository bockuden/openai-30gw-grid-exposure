"""Command-line entry points for reproducible project workflows."""

from __future__ import annotations

from argparse import ArgumentParser
import csv
import json
from pathlib import Path

from grid_stress_test.scenarios.runner import run_deterministic_study


def main() -> None:
    parser = ArgumentParser(description="US grid AI load stress test")
    commands = parser.add_subparsers(dest="command", required=True)
    deterministic = commands.add_parser("deterministic", help="run the deterministic adequacy study")
    deterministic.add_argument("--config", type=Path, required=True)
    deterministic.add_argument("--output-dir", type=Path, required=True)
    supply = commands.add_parser("supply-backtest", help="compare two preserved generator vintages")
    supply.add_argument("--database-path", type=Path, required=True)
    supply.add_argument("--source-manifest-id", required=True)
    supply.add_argument("--outcome-manifest-id", required=True)
    supply.add_argument("--cutoff-utc", required=True, help="ISO-8601 timestamp")
    supply.add_argument("--output-dir", type=Path, required=True)
    probabilistic = commands.add_parser("probabilistic", help="run the fixed-seed illustrative Monte Carlo study")
    probabilistic.add_argument("--config", type=Path, required=True)
    probabilistic.add_argument("--output-dir", type=Path, required=True)
    acquire = commands.add_parser("acquire", help="create or verify the single complete V3 ISO-NE snapshot")
    acquire.add_argument("--all", action="store_true", dest="acquire_all", help="acquire the complete frozen V3 registry")
    acquire.add_argument("--snapshot-id", required=True)
    acquire.add_argument("--registry", type=Path, default=Path("configs/v3_source_registry.json"))
    acquire.add_argument("--targets", type=Path, default=Path("configs/v3_acquisition_targets.json"))
    acquire.add_argument("--output-root", type=Path, default=Path("data/raw/snapshots"))
    acquire.add_argument("--cache-root", type=Path, default=Path("data/cache/v3_acquisition"))
    acquire_v4 = commands.add_parser("acquire-v4", help="create or verify the complete automatic V4 BA-level snapshot")
    acquire_v4.add_argument("--all", action="store_true", dest="acquire_all", help="acquire every required automatic V4 artifact")
    acquire_v4.add_argument("--snapshot-id", required=True)
    acquire_v4.add_argument("--output-root", type=Path, default=Path("data/raw/snapshots"))
    acquire_v4.add_argument("--cache-root", type=Path, default=Path("data/cache/v4_acquisition"))
    manual_plan = commands.add_parser("acquisition-manual-plan", help="list browser download staging paths for V3 ISO-NE sources")
    manual_plan.add_argument("--registry", type=Path, default=Path("configs/v3_source_registry.json"))
    manual_plan.add_argument("--targets", type=Path, default=Path("configs/v3_acquisition_targets.json"))
    verify = commands.add_parser("verify-snapshot", help="verify all files in an immutable snapshot")
    verify.add_argument("index", type=Path)
    normalize_v3 = commands.add_parser("normalize-v3", help="normalize a frozen V3 ISO-NE snapshot offline into SQLite")
    normalize_v3.add_argument("index", type=Path, help="path to snapshot-index.json")
    normalize_v3.add_argument("--database-path", type=Path, default=Path("data/processed/v3_iso_ne.sqlite"))
    normalize_v4 = commands.add_parser("normalize-v4", help="normalize a frozen V4 BA-level snapshot offline into SQLite")
    normalize_v4.add_argument("index", type=Path, help="path to snapshot-index.json")
    normalize_v4.add_argument("--database-path", type=Path, default=Path("data/processed/v4_openai_30gw.sqlite"))
    qc_v4 = commands.add_parser("quality-control-v4", help="run offline V4 historical quality and BA boundary audit")
    qc_v4.add_argument("--database-path", type=Path, default=Path("data/processed/v4_openai_30gw.sqlite"))
    qc_v4.add_argument("--output-dir", type=Path, default=Path("reports/tables"))
    qc_v4.add_argument("--audit-id", default="v4-quality-2026-07-15")
    phase5_v4 = commands.add_parser("baseline-metrics-v4", help="run Phase 5 V4 baseline BA exposure metrics")
    phase5_v4.add_argument("--database-path", type=Path, default=Path("data/processed/v4_openai_30gw.sqlite"))
    phase5_v4.add_argument("--eligibility-path", type=Path, default=Path("reports/tables/v4_ba_year_eligibility.json"))
    phase5_v4.add_argument("--output-dir", type=Path, default=Path("reports/tables"))
    phase6_v4 = commands.add_parser("openai-ledger-v4", help="run Phase 6 V4 OpenAI evidence ledger and site-mapping audit")
    phase6_v4.add_argument("--database-path", type=Path, default=Path("data/processed/v4_openai_30gw.sqlite"))
    phase6_v4.add_argument("--output-dir", type=Path, default=Path("reports/tables"))
    phase7_v4 = commands.add_parser("allocation-scenarios-v4", help="run Phase 7 V4 allocation scenarios")
    phase7_v4.add_argument("--database-path", type=Path, default=Path("data/processed/v4_openai_30gw.sqlite"))
    phase7_v4.add_argument("--baseline-metrics-path", type=Path, default=Path("reports/tables/v4_baseline_ba_metrics.json"))
    phase7_v4.add_argument("--output-dir", type=Path, default=Path("reports/tables"))
    phase8_v4 = commands.add_parser("deterministic-exposure-v4", help="run Phase 8 V4 deterministic descriptive exposure engine")
    phase8_v4.add_argument("--database-path", type=Path, default=Path("data/processed/v4_openai_30gw.sqlite"))
    phase8_v4.add_argument("--baseline-metrics-path", type=Path, default=Path("reports/tables/v4_baseline_ba_metrics.json"))
    phase8_v4.add_argument("--allocation-scenarios-path", type=Path, default=Path("reports/tables/v4_allocation_scenarios.json"))
    phase8_v4.add_argument("--output-dir", type=Path, default=Path("reports/tables"))
    phase9_v4 = commands.add_parser("robustness-checks-v4", help="run Phase 9 V4 robustness and retrospective checks")
    phase9_v4.add_argument("--database-path", type=Path, default=Path("data/processed/v4_openai_30gw.sqlite"))
    phase9_v4.add_argument("--baseline-metrics-path", type=Path, default=Path("reports/tables/v4_baseline_ba_metrics.json"))
    phase9_v4.add_argument("--allocation-scenarios-path", type=Path, default=Path("reports/tables/v4_allocation_scenarios.json"))
    phase9_v4.add_argument("--output-dir", type=Path, default=Path("reports/tables"))
    phase10_v4 = commands.add_parser("research-package-v4", help="run Phase 10 V4 research package and visual outputs")
    phase10_v4.add_argument("--tables-dir", type=Path, default=Path("reports/tables"))
    phase10_v4.add_argument("--figures-dir", type=Path, default=Path("reports/figures"))
    phase10_v4.add_argument("--docs-dir", type=Path, default=Path("docs"))
    build_v4 = commands.add_parser("build-v4", help="verify a frozen snapshot and rebuild every V4 output offline")
    build_v4.add_argument("index", type=Path, help="path to the complete V4 snapshot-index.json")
    build_v4.add_argument("--database-path", type=Path, default=Path("data/processed/v4_openai_30gw.sqlite"))
    build_v4.add_argument("--tables-dir", type=Path, default=Path("reports/tables"))
    build_v4.add_argument("--figures-dir", type=Path, default=Path("reports/figures"))
    build_v4.add_argument("--docs-dir", type=Path, default=Path("docs"))
    build_v4.add_argument("--audit-id", default="v4-quality-release")
    qc_v3 = commands.add_parser("quality-control-v3", help="run offline V3 quality control and freeze its reconciliation snapshot")
    qc_v3.add_argument("--database-path", type=Path, default=Path("data/processed/v3_iso_ne.sqlite"))
    qc_v3.add_argument("--output-dir", type=Path, default=Path("reports/tables"))
    qc_v3.add_argument("--analysis-snapshot-id", default="v3-analysis-2026-07-13-qc1")
    demand_bt_v3 = commands.add_parser("demand-backtest-v3", help="run V3 leakage-safe demand backtests against preserved CELT vintages")
    demand_bt_v3.add_argument("--database-path", type=Path, default=Path("data/processed/v3_iso_ne.sqlite"))
    demand_bt_v3.add_argument("--registry-path", type=Path, default=Path("configs/v3_source_registry.json"))
    demand_bt_v3.add_argument("--output-dir", type=Path, default=Path("reports/tables"))
    demand_bt_v3.add_argument("--forecast-vintage", action="append", dest="forecast_vintages", help="repeat for each CELT vintage to include; default is 2023 and 2024")
    demand_bt_v3.add_argument("--min-coverage-ratio", type=float, default=0.98)
    phase6_v3 = commands.add_parser("capacity-ledger-v3", help="run Phase 6 ISO-NE capacity ledgering and supply backtest")
    phase6_v3.add_argument("--database-path", type=Path, default=Path("data/processed/v3_iso_ne.sqlite"))
    phase6_v3.add_argument("--output-dir", type=Path, default=Path("reports/tables"))
    phase6_v3.add_argument("--cutoff-utc", default="2024-06-01T00:00:00+00:00")
    phase7_v3 = commands.add_parser("large-loads-v3", help="run Phase 7 ISO-NE large-load assumptions and sensitivity paths")
    phase7_v3.add_argument("--database-path", type=Path, default=Path("data/processed/v3_iso_ne.sqlite"))
    phase7_v3.add_argument("--output-dir", type=Path, default=Path("reports/tables"))
    phase8_v3 = commands.add_parser("adequacy-scenarios-v3", help="run Phase 8 ISO-NE deterministic adequacy screening")
    phase8_v3.add_argument("--database-path", type=Path, default=Path("data/processed/v3_iso_ne.sqlite"))
    phase8_v3.add_argument("--output-dir", type=Path, default=Path("reports/tables"))
    phase8_v3.add_argument("--forecast-vintage", default="2026")
    phase8_v3.add_argument("--analysis-snapshot-id", default="v3-analysis-2026-07-13-qc1")
    args = parser.parse_args()

    if args.command == "deterministic":
        results = run_deterministic_study(args.config)
        args.output_dir.mkdir(parents=True, exist_ok=True)
        rows = [result.as_dict() for result in results]
        (args.output_dir / "deterministic_adequacy_results.json").write_text(
            json.dumps(rows, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        with (args.output_dir / "deterministic_adequacy_results.csv").open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    elif args.command == "supply-backtest":
        from datetime import datetime

        from grid_stress_test.backtest.supply import run_supply_backtest, write_supply_backtest_outputs
        from grid_stress_test.storage.sqlite import load_generator_records

        cutoff = datetime.fromisoformat(args.cutoff_utc.replace("Z", "+00:00"))
        result, outcomes = run_supply_backtest(
            load_generator_records(source_manifest_id=args.source_manifest_id, path=args.database_path),
            load_generator_records(source_manifest_id=args.outcome_manifest_id, path=args.database_path),
            cutoff_utc=cutoff,
        )
        summary_path, outcomes_path = write_supply_backtest_outputs(result, outcomes, output_dir=args.output_dir)
        print(json.dumps({"summary_path": str(summary_path), "outcomes_path": str(outcomes_path)}, indent=2))
    elif args.command == "probabilistic":
        from grid_stress_test.scenarios.probabilistic_runner import run_probabilistic_study, write_tornado_chart

        summary, sensitivity = run_probabilistic_study(args.config)
        args.output_dir.mkdir(parents=True, exist_ok=True)
        summary_path = args.output_dir / "probabilistic_adequacy_summary.json"
        sensitivity_path = args.output_dir / "probabilistic_sensitivity.json"
        summary_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        sensitivity_path.write_text(json.dumps(sensitivity, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        chart_path = write_tornado_chart(sensitivity, path=args.output_dir.parent / "figures" / "probabilistic_sensitivity_tornado.svg")
        print(json.dumps({"summary_path": str(summary_path), "sensitivity_path": str(sensitivity_path), "chart_path": str(chart_path)}, indent=2))
    elif args.command == "acquire":
        if not args.acquire_all:
            parser.error("acquire requires --all so partial full-study snapshots cannot be mistaken for complete ones")
        from grid_stress_test.acquisition import acquire_snapshot

        index = acquire_snapshot(
            args.snapshot_id,
            registry_path=args.registry,
            targets_path=args.targets,
            output_root=args.output_root,
            cache_root=args.cache_root,
        )
        print(json.dumps({"snapshot_id": index["snapshot_id"], "state": index["state"], "summary": index["summary"]}, indent=2))
    elif args.command == "verify-snapshot":
        from grid_stress_test.acquisition import verify_snapshot

        index = verify_snapshot(args.index)
        print(json.dumps({"snapshot_id": index["snapshot_id"], "state": index["state"], "summary": index["summary"]}, indent=2))
    elif args.command == "acquire-v4":
        if not args.acquire_all:
            parser.error("acquire-v4 requires --all so partial V4 snapshots cannot be mistaken for complete ones")
        from grid_stress_test.acquisition_v4 import acquire_v4_snapshot

        index = acquire_v4_snapshot(args.snapshot_id, output_root=args.output_root, cache_root=args.cache_root)
        print(json.dumps({"snapshot_id": index["snapshot_id"], "state": index["state"], "summary": index["summary"]}, indent=2))
    elif args.command == "normalize-v3":
        from grid_stress_test.storage.v3_sqlite import normalize_v3_snapshot

        print(json.dumps(normalize_v3_snapshot(args.index, args.database_path), indent=2))
    elif args.command == "normalize-v4":
        from grid_stress_test.storage.v4_sqlite import normalize_v4_snapshot

        print(json.dumps(normalize_v4_snapshot(args.index, args.database_path), indent=2))
    elif args.command == "quality-control-v4":
        from grid_stress_test.quality.v4 import run_v4_quality_control

        print(json.dumps(run_v4_quality_control(args.database_path, args.output_dir, audit_id=args.audit_id), indent=2))
    elif args.command == "baseline-metrics-v4":
        from grid_stress_test.metrics.v4 import run_v4_baseline_metrics

        print(json.dumps(run_v4_baseline_metrics(args.database_path, args.eligibility_path, args.output_dir), indent=2))
    elif args.command == "openai-ledger-v4":
        from grid_stress_test.evidence.v4 import run_v4_openai_evidence_ledger

        print(json.dumps(run_v4_openai_evidence_ledger(args.database_path, args.output_dir), indent=2))
    elif args.command == "allocation-scenarios-v4":
        from grid_stress_test.scenarios.v4 import run_v4_allocation_scenarios

        print(json.dumps(run_v4_allocation_scenarios(args.database_path, args.baseline_metrics_path, args.output_dir), indent=2))
    elif args.command == "deterministic-exposure-v4":
        from grid_stress_test.exposure.v4 import run_v4_deterministic_exposure

        print(json.dumps(
            run_v4_deterministic_exposure(
                args.database_path,
                args.baseline_metrics_path,
                args.allocation_scenarios_path,
                args.output_dir,
            ),
            indent=2,
        ))
    elif args.command == "robustness-checks-v4":
        from grid_stress_test.robustness.v4 import run_v4_robustness_checks

        print(json.dumps(
            run_v4_robustness_checks(
                args.database_path,
                args.baseline_metrics_path,
                args.allocation_scenarios_path,
                args.output_dir,
            ),
            indent=2,
        ))
    elif args.command == "research-package-v4":
        from grid_stress_test.publish.v4 import build_v4_research_package

        print(json.dumps(
            build_v4_research_package(
                tables_dir=args.tables_dir,
                figures_dir=args.figures_dir,
                docs_dir=args.docs_dir,
            ),
            indent=2,
        ))
    elif args.command == "build-v4":
        from grid_stress_test.workflows.v4 import build_v4_offline

        print(json.dumps(
            build_v4_offline(
                args.index,
                database_path=args.database_path,
                tables_dir=args.tables_dir,
                figures_dir=args.figures_dir,
                docs_dir=args.docs_dir,
                audit_id=args.audit_id,
            ),
            indent=2,
        ))
    elif args.command == "quality-control-v3":
        from grid_stress_test.quality.v3 import run_v3_quality_control

        print(json.dumps(run_v3_quality_control(args.database_path, args.output_dir, analysis_snapshot_id=args.analysis_snapshot_id), indent=2))
    elif args.command == "demand-backtest-v3":
        from grid_stress_test.backtest.v3_demand import run_v3_demand_backtest, write_v3_demand_backtest_outputs, write_v3_mae_chart

        rows, summary = run_v3_demand_backtest(
            args.database_path,
            registry_path=args.registry_path,
            forecast_vintages=tuple(args.forecast_vintages or ("2023", "2024")),
            min_coverage_ratio=args.min_coverage_ratio,
        )
        rows_path, summary_path, report_path = write_v3_demand_backtest_outputs(rows, summary, output_dir=args.output_dir)
        chart_path = write_v3_mae_chart(summary, path=args.output_dir.parent / "figures" / "v3_demand_backtest_mae.svg")
        print(json.dumps({"rows_path": str(rows_path), "summary_path": str(summary_path), "report_path": str(report_path), "chart_path": str(chart_path)}, indent=2))
    elif args.command == "capacity-ledger-v3":
        from datetime import datetime

        from grid_stress_test.capacity.v3 import run_phase6_capacity_ledger

        cutoff = datetime.fromisoformat(args.cutoff_utc.replace("Z", "+00:00"))
        print(json.dumps(run_phase6_capacity_ledger(args.database_path, args.output_dir, cutoff_utc=cutoff), indent=2))
    elif args.command == "large-loads-v3":
        from grid_stress_test.scenarios.v3_large_load import run_phase7_large_loads

        print(json.dumps(run_phase7_large_loads(args.database_path, args.output_dir), indent=2))
    elif args.command == "adequacy-scenarios-v3":
        from grid_stress_test.adequacy.v3 import run_phase8_adequacy

        print(json.dumps(run_phase8_adequacy(
            args.database_path, args.output_dir,
            forecast_vintage=args.forecast_vintage,
            analysis_snapshot_id=args.analysis_snapshot_id,
        ), indent=2))
    elif args.command == "acquisition-manual-plan":
        from grid_stress_test.acquisition import manual_acquisition_plan

        print(json.dumps(manual_acquisition_plan(registry_path=args.registry, targets_path=args.targets), indent=2))


if __name__ == "__main__":
    main()
