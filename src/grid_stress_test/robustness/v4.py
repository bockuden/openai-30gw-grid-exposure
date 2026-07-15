"""Phase 9 robustness and retrospective checks for V4."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import csv
import json
from pathlib import Path
import sqlite3


REFERENCE_YEAR = 2025
WEATHER_YEARS = (2023, 2024, 2025)
TOP_N = 10


@dataclass(frozen=True, slots=True)
class RankStabilityRow:
    scenario_id: str
    comparison_kind: str
    reference_year: int
    comparison_year: int
    compared_ba_count: int
    common_ba_count: int
    top10_overlap_count: int
    top10_overlap_rate: float | None
    mean_absolute_rank_shift: float | None
    max_rank_shift: int | None

    def as_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class RealizationOutcomeRow:
    ba_code: str
    technology: str
    proposed_project_count_2024_05: int
    proposed_nameplate_mw_2024_05: float
    completed_count_by_2026_05: int
    canceled_count_by_2026_05: int
    still_proposed_count_by_2026_05: int
    other_status_count_by_2026_05: int
    delayed_still_proposed_count_by_2026_05: int
    completion_rate_pct: float | None
    cancellation_rate_pct: float | None

    def as_dict(self) -> dict[str, object]:
        return asdict(self)


def run_v4_robustness_checks(
    database_path: Path,
    baseline_metrics_path: Path,
    allocation_scenarios_path: Path,
    output_dir: Path,
) -> dict[str, object]:
    """Run Phase 9 robustness and retrospective checks offline."""

    baseline_rows = json.loads(Path(baseline_metrics_path).read_text(encoding="utf-8"))
    allocation_rows = json.loads(Path(allocation_scenarios_path).read_text(encoding="utf-8"))
    baseline_by_year = _baseline_by_year(baseline_rows)
    allocation_by_scenario = _allocation_by_scenario(allocation_rows)

    ranked_scenarios = sorted(allocation_by_scenario)
    rank_rows = _build_rank_stability_rows(baseline_by_year, allocation_by_scenario, ranked_scenarios)

    connection = sqlite3.connect(database_path)
    connection.row_factory = sqlite3.Row
    realization_rows = _realization_outcomes(connection)
    connection.close()

    summary = _build_summary(rank_rows, realization_rows, ranked_scenarios)

    output_dir.mkdir(parents=True, exist_ok=True)
    rank_json = output_dir / "v4_rank_stability.json"
    rank_csv = output_dir / "v4_rank_stability.csv"
    realization_json = output_dir / "v4_realization_outcomes.json"
    realization_csv = output_dir / "v4_realization_outcomes.csv"
    summary_json = output_dir / "v4_robustness_summary.json"
    report_md = output_dir / "v4_robustness_checks.md"

    rank_payload = [row.as_dict() for row in rank_rows]
    rank_json.write_text(json.dumps(rank_payload, indent=2) + "\n", encoding="utf-8")
    with rank_csv.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rank_payload[0]))
        writer.writeheader()
        writer.writerows(rank_payload)

    realization_payload = [row.as_dict() for row in realization_rows]
    realization_json.write_text(json.dumps(realization_payload, indent=2) + "\n", encoding="utf-8")
    with realization_csv.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(realization_payload[0]))
        writer.writeheader()
        writer.writerows(realization_payload)

    summary_json.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    report_md.write_text(_render_markdown(rank_rows, realization_rows, summary), encoding="utf-8")

    return {
        "database": str(database_path),
        "baseline_metrics_path": str(baseline_metrics_path),
        "allocation_scenarios_path": str(allocation_scenarios_path),
        "rank_stability_json": str(rank_json),
        "rank_stability_csv": str(rank_csv),
        "realization_outcomes_json": str(realization_json),
        "realization_outcomes_csv": str(realization_csv),
        "summary_json": str(summary_json),
        "report_md": str(report_md),
        "rank_stability_rows": len(rank_rows),
        "realization_rows": len(realization_rows),
        "scenario_count": len(ranked_scenarios),
    }


def _baseline_by_year(rows: list[dict[str, object]]) -> dict[int, dict[str, dict[str, object]]]:
    by_year: dict[int, dict[str, dict[str, object]]] = {}
    for row in rows:
        by_year.setdefault(int(row["year"]), {})[str(row["ba_code"])] = row
    return by_year


def _allocation_by_scenario(rows: list[dict[str, object]]) -> dict[str, dict[str, dict[str, object]]]:
    by_scenario: dict[str, dict[str, dict[str, object]]] = {}
    for row in rows:
        by_scenario.setdefault(str(row["scenario_id"]), {})[str(row["ba_code"])] = row
    return by_scenario


def _build_rank_stability_rows(
    baseline_by_year: dict[int, dict[str, dict[str, object]]],
    allocation_by_scenario: dict[str, dict[str, dict[str, object]]],
    scenarios: list[str],
) -> list[RankStabilityRow]:
    rows: list[RankStabilityRow] = []
    for scenario_id in scenarios:
        scenario_allocations = allocation_by_scenario[scenario_id]
        reference_all = _ranked_rows_for_year(baseline_by_year, scenario_allocations, REFERENCE_YEAR, include_exclusions=True)
        reference_accepted = _ranked_rows_for_year(baseline_by_year, scenario_allocations, REFERENCE_YEAR, include_exclusions=False)

        for year in WEATHER_YEARS:
            comparison = _ranked_rows_for_year(baseline_by_year, scenario_allocations, year, include_exclusions=True)
            rows.append(_compare_rankings(scenario_id, "weather_year", REFERENCE_YEAR, year, reference_all, comparison))

        rows.append(
            _compare_rankings(
                scenario_id,
                "missing_data_sensitivity",
                REFERENCE_YEAR,
                REFERENCE_YEAR,
                reference_all,
                reference_accepted,
            )
        )
    return rows


def _ranked_rows_for_year(
    baseline_by_year: dict[int, dict[str, dict[str, object]]],
    allocations: dict[str, dict[str, object]],
    year: int,
    *,
    include_exclusions: bool,
) -> list[dict[str, object]]:
    year_rows = baseline_by_year.get(year, {})
    ranked: list[dict[str, object]] = []
    for ba_code, allocation in allocations.items():
        baseline = year_rows.get(ba_code)
        if baseline is None:
            continue
        if not include_exclusions and str(baseline.get("quality_status")) != "accepted_for_historical_screening":
            continue
        peak = float(baseline["annual_peak_demand_mw"])
        allocation_mw = float(allocation.get("incremental_peak_mw", allocation["allocation_mw"]))
        peak_growth_pct = allocation_mw / peak * 100.0 if peak else None
        import_dependency_pct = float(baseline.get("peak_period_net_import_share_pct") or 0.0)
        ranked.append(
            {
                "ba_code": ba_code,
                "peak_growth_pct": peak_growth_pct or 0.0,
                "import_dependency_pct": import_dependency_pct,
            }
        )
    return sorted(
        ranked,
        key=lambda row: (-float(row["peak_growth_pct"]), -float(row["import_dependency_pct"]), str(row["ba_code"])),
    )


def _compare_rankings(
    scenario_id: str,
    comparison_kind: str,
    reference_year: int,
    comparison_year: int,
    reference_rows: list[dict[str, object]],
    comparison_rows: list[dict[str, object]],
) -> RankStabilityRow:
    reference_ranks = {str(row["ba_code"]): index + 1 for index, row in enumerate(reference_rows)}
    comparison_ranks = {str(row["ba_code"]): index + 1 for index, row in enumerate(comparison_rows)}
    common = sorted(set(reference_ranks) & set(comparison_ranks))
    rank_shifts = [abs(reference_ranks[ba] - comparison_ranks[ba]) for ba in common]
    ref_top = {str(row["ba_code"]) for row in reference_rows[:TOP_N]}
    cmp_top = {str(row["ba_code"]) for row in comparison_rows[:TOP_N]}
    top_overlap = len(ref_top & cmp_top)
    return RankStabilityRow(
        scenario_id=scenario_id,
        comparison_kind=comparison_kind,
        reference_year=reference_year,
        comparison_year=comparison_year,
        compared_ba_count=len(comparison_rows),
        common_ba_count=len(common),
        top10_overlap_count=top_overlap,
        top10_overlap_rate=(top_overlap / TOP_N) if TOP_N else None,
        mean_absolute_rank_shift=(sum(rank_shifts) / len(rank_shifts)) if rank_shifts else None,
        max_rank_shift=max(rank_shifts) if rank_shifts else None,
    )


def _realization_outcomes(connection: sqlite3.Connection) -> list[RealizationOutcomeRow]:
    source_rows = connection.execute(
        """
        SELECT
          plant_id_eia,
          generator_id,
          ba_code,
          technology,
          COALESCE(nameplate_mw, 0.0) AS nameplate_mw,
          planned_operating_date
        FROM generator_vintage
        WHERE source_vintage = '2024-05'
          AND generator_status = 'proposed'
          AND ba_code IS NOT NULL
          AND planned_operating_date IS NOT NULL
          AND CAST(substr(planned_operating_date, 1, 4) AS INTEGER) <= 2030
        """
    ).fetchall()
    later_rows = {
        (int(row["plant_id_eia"]), str(row["generator_id"])): row
        for row in connection.execute(
            """
            SELECT
              plant_id_eia,
              generator_id,
              ba_code,
              technology,
              generator_status,
              planned_operating_date
            FROM generator_vintage
            WHERE source_vintage = '2026-05'
            """
        ).fetchall()
    }

    grouped: dict[tuple[str, str], dict[str, float]] = {}
    for row in source_rows:
        ba_code = str(row["ba_code"])
        technology = str(row["technology"])
        key = (ba_code, technology)
        later = later_rows.get((int(row["plant_id_eia"]), str(row["generator_id"])))
        stats = grouped.setdefault(
            key,
            {
                "project_count": 0,
                "nameplate_mw": 0.0,
                "completed": 0,
                "canceled": 0,
                "still_proposed": 0,
                "other": 0,
                "delayed_still_proposed": 0,
            },
        )
        stats["project_count"] += 1
        stats["nameplate_mw"] += float(row["nameplate_mw"])

        later_status = str(later["generator_status"]) if later is not None else "missing"
        if later_status == "operating":
            stats["completed"] += 1
        elif later_status == "canceled":
            stats["canceled"] += 1
        elif later_status == "proposed":
            stats["still_proposed"] += 1
            src_date = str(row["planned_operating_date"])
            later_date = str(later["planned_operating_date"]) if later["planned_operating_date"] is not None else ""
            if later_date and later_date > src_date:
                stats["delayed_still_proposed"] += 1
        else:
            stats["other"] += 1

    result: list[RealizationOutcomeRow] = []
    for (ba_code, technology), stats in sorted(grouped.items()):
        total = int(stats["project_count"])
        completed = int(stats["completed"])
        canceled = int(stats["canceled"])
        result.append(
            RealizationOutcomeRow(
                ba_code=ba_code,
                technology=technology,
                proposed_project_count_2024_05=total,
                proposed_nameplate_mw_2024_05=round(float(stats["nameplate_mw"]), 6),
                completed_count_by_2026_05=completed,
                canceled_count_by_2026_05=canceled,
                still_proposed_count_by_2026_05=int(stats["still_proposed"]),
                other_status_count_by_2026_05=int(stats["other"]),
                delayed_still_proposed_count_by_2026_05=int(stats["delayed_still_proposed"]),
                completion_rate_pct=(completed / total * 100.0) if total else None,
                cancellation_rate_pct=(canceled / total * 100.0) if total else None,
            )
        )
    return result


def _build_summary(
    rank_rows: list[RankStabilityRow],
    realization_rows: list[RealizationOutcomeRow],
    scenarios: list[str],
) -> dict[str, object]:
    weather_rows = [row for row in rank_rows if row.comparison_kind == "weather_year"]
    missing_rows = [row for row in rank_rows if row.comparison_kind == "missing_data_sensitivity"]
    total_projects = sum(row.proposed_project_count_2024_05 for row in realization_rows)
    total_completed = sum(row.completed_count_by_2026_05 for row in realization_rows)
    total_canceled = sum(row.canceled_count_by_2026_05 for row in realization_rows)
    total_still_proposed = sum(row.still_proposed_count_by_2026_05 for row in realization_rows)
    total_other = sum(row.other_status_count_by_2026_05 for row in realization_rows)
    total_delayed = sum(row.delayed_still_proposed_count_by_2026_05 for row in realization_rows)
    return {
        "reference_year": REFERENCE_YEAR,
        "weather_years": list(WEATHER_YEARS),
        "scenario_count": len(scenarios),
        "weather_rank_stability": {
            "row_count": len(weather_rows),
            "average_top10_overlap_rate": _avg([row.top10_overlap_rate for row in weather_rows]),
            "average_mean_absolute_rank_shift": _avg([row.mean_absolute_rank_shift for row in weather_rows]),
        },
        "missing_data_sensitivity": {
            "row_count": len(missing_rows),
            "average_top10_overlap_rate": _avg([row.top10_overlap_rate for row in missing_rows]),
            "average_mean_absolute_rank_shift": _avg([row.mean_absolute_rank_shift for row in missing_rows]),
        },
        "realization_outcomes": {
            "cohort_definition": "2024-05 proposed generators with planned_operating_date <= 2030 and non-null BA code, compared against 2026-05 status",
            "project_count": total_projects,
            "completed_count": total_completed,
            "canceled_count": total_canceled,
            "still_proposed_count": total_still_proposed,
            "other_or_missing_status_count": total_other,
            "delayed_still_proposed_count": total_delayed,
            "status_reconciliation_count": total_completed + total_canceled + total_still_proposed + total_other,
            "completion_rate_pct": (total_completed / total_projects * 100.0) if total_projects else None,
            "cancellation_rate_pct": (total_canceled / total_projects * 100.0) if total_projects else None,
        },
        "unmodeled_sensitivity_boundaries": {
            "peak_coincidence": "not_assessable_without_source_backed_site electrical conversion or coincidence factors",
            "future_retirements": "not_assessable_in_the_accepted_2026_05_eia860m_extract",
            "future_import_capability": "prohibited_historical_interchange_is_not_transfer_capability",
        },
    }


def _avg(values: list[float | None]) -> float | None:
    kept = [float(value) for value in values if value is not None]
    if not kept:
        return None
    return round(sum(kept) / len(kept), 6)


def _render_markdown(
    rank_rows: list[RankStabilityRow],
    realization_rows: list[RealizationOutcomeRow],
    summary: dict[str, object],
) -> str:
    weather_rows = [row for row in rank_rows if row.comparison_kind == "weather_year"]
    missing_rows = [row for row in rank_rows if row.comparison_kind == "missing_data_sensitivity"]
    top_realization = sorted(realization_rows, key=lambda row: row.proposed_nameplate_mw_2024_05, reverse=True)[:10]
    lines = [
        "# V4 Robustness and Retrospective Checks",
        "",
        "These checks test sensitivity and data stability. They do not upgrade V4 into a transmission or resource-adequacy study.",
        "",
        "## Summary",
        "",
        f"- Reference weather year: {summary['reference_year']}",
        f"- Weather-year comparison rows: {len(weather_rows)}",
        f"- Missing-data sensitivity rows: {len(missing_rows)}",
        f"- Average top-10 overlap across weather years: {_format_metric(summary['weather_rank_stability']['average_top10_overlap_rate'], suffix='')}",
        f"- Average mean absolute rank shift across weather years: {_format_metric(summary['weather_rank_stability']['average_mean_absolute_rank_shift'])}",
        f"- 2024-05 proposed cohort project count: {summary['realization_outcomes']['project_count']}",
        f"- 2026-05 completion rate for that cohort: {_format_metric(summary['realization_outcomes']['completion_rate_pct'], suffix='%')}",
        f"- Other or missing later statuses: {summary['realization_outcomes']['other_or_missing_status_count']}",
        f"- Still-proposed projects with a later planned date: {summary['realization_outcomes']['delayed_still_proposed_count']}",
        "- Peak coincidence and future-retirement sensitivities remain explicitly not assessable rather than receiving invented values.",
        "",
        "## Largest proposed cohorts in the realization check",
        "",
    ]
    lines.extend(
        f"- {row.ba_code} / {row.technology}: {row.proposed_project_count_2024_05} projects, {row.proposed_nameplate_mw_2024_05:,.0f} MW, completed {row.completed_count_by_2026_05}, canceled {row.canceled_count_by_2026_05}, still proposed {row.still_proposed_count_by_2026_05}"
        for row in top_realization
    )
    return "\n".join(lines) + "\n"


def _format_metric(value: object, *, suffix: str = "") -> str:
    if value is None:
        return "n/a"
    return f"{float(value):.2f}{suffix}"
