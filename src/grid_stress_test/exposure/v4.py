"""Deterministic descriptive exposure engine for the V4 BA-level screen."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import csv
import json
from pathlib import Path
import sqlite3

from grid_stress_test.contracts.v4 import BaYearExposure, V4_VERSION


TARGET_YEAR = 2030


@dataclass(frozen=True, slots=True)
class V4ExposureRow:
    scenario_id: str
    scenario_classification: str
    ba_code: str
    year: int
    baseline_reference_year: int
    quality_status: str
    quality_rationale: str
    status: str
    baseline_peak_mw: float
    ai_incremental_peak_mw: float
    scenario_peak_mw: float
    peak_growth_pct: float | None
    observed_generation_reference_mw: float | None
    historical_net_import_mw: float | None
    historical_import_dependency_pct: float | None
    planned_additions_nameplate_mw_through_2030: float
    planned_retirements_nameplate_mw_through_2030: float | None
    planned_nameplate_delta_mw: float | None
    planned_retirements_status: str
    exposure_level: str
    allocation_rule: str
    source_manifest_ids: tuple[str, ...]

    def as_dict(self) -> dict[str, object]:
        payload = asdict(self)
        payload["source_manifest_ids"] = list(self.source_manifest_ids)
        return payload


def run_v4_deterministic_exposure(
    database_path: Path,
    baseline_metrics_path: Path,
    allocation_scenarios_path: Path,
    output_dir: Path,
) -> dict[str, object]:
    """Run the descriptive V4 exposure engine for 2030 scenario allocations."""

    baseline_rows = json.loads(Path(baseline_metrics_path).read_text(encoding="utf-8"))
    allocation_rows = json.loads(Path(allocation_scenarios_path).read_text(encoding="utf-8"))
    scenario_summary_rows = _load_allocation_summary(allocation_scenarios_path)
    latest_baseline = _latest_rows_by_ba(baseline_rows)
    if not latest_baseline:
        raise ValueError("No baseline BA metrics were found; run baseline-metrics-v4 first")
    if not allocation_rows:
        raise ValueError("No allocation scenario rows were found; run allocation-scenarios-v4 first")

    connection = sqlite3.connect(database_path)
    connection.row_factory = sqlite3.Row
    target_manifest_id = _target_manifest_id(connection)
    generator_manifest_id = _generator_manifest_id(connection)
    planned_through_2030, retirements_through_2030, planned_retirements_available = _planned_nameplate_through_2030(connection)
    hourly_manifests = _hourly_manifest_ids_by_ba_year(connection)
    connection.close()

    rows: list[V4ExposureRow] = []
    for allocation in allocation_rows:
        ba_code = str(allocation["ba_code"])
        baseline = latest_baseline.get(ba_code)
        if baseline is None:
            continue

        baseline_peak_mw = float(baseline["annual_peak_demand_mw"])
        incremental_mw = float(allocation.get("incremental_peak_mw", allocation["allocation_mw"]))
        scenario_peak_mw = baseline_peak_mw + incremental_mw
        peak_growth_pct = _ratio_or_none(incremental_mw, baseline_peak_mw, scale=100.0)
        observed_generation_reference_mw = _peak_generation_reference_mw(baseline)
        historical_net_import_mw = (
            max(baseline_peak_mw - observed_generation_reference_mw, 0.0)
            if observed_generation_reference_mw is not None
            else None
        )
        historical_import_dependency_pct = _optional_float(baseline.get("peak_period_net_import_share_pct"))
        additions_2030 = planned_through_2030.get(ba_code, 0.0)
        retirements_2030 = retirements_through_2030.get(ba_code, 0.0) if planned_retirements_available else None
        planned_delta_mw = additions_2030 - retirements_2030 if retirements_2030 is not None else None
        source_manifest_ids = tuple(
            [target_manifest_id, *hourly_manifests.get((ba_code, int(baseline["year"])), ()), generator_manifest_id]
        )
        contract = BaYearExposure(
            ba_code=ba_code,
            year=TARGET_YEAR,
            scenario_id=str(allocation["scenario_id"]),
            status="assessable",
            source_manifest_ids=source_manifest_ids,
            config_version=V4_VERSION,
            peak_demand_mw=scenario_peak_mw,
            incremental_load_mw=incremental_mw,
            observed_generation_reference_mw=observed_generation_reference_mw,
            planned_nameplate_delta_mw=planned_delta_mw,
            import_dependence_pct=historical_import_dependency_pct,
        )
        rows.append(
            V4ExposureRow(
                scenario_id=contract.scenario_id,
                scenario_classification=str(allocation["classification"]),
                ba_code=ba_code,
                year=TARGET_YEAR,
                baseline_reference_year=int(baseline["year"]),
                quality_status=str(baseline.get("quality_status", "unknown")),
                quality_rationale=str(baseline.get("quality_rationale", "")),
                status=contract.status,
                baseline_peak_mw=baseline_peak_mw,
                ai_incremental_peak_mw=incremental_mw,
                scenario_peak_mw=scenario_peak_mw,
                peak_growth_pct=peak_growth_pct,
                observed_generation_reference_mw=observed_generation_reference_mw,
                historical_net_import_mw=historical_net_import_mw,
                historical_import_dependency_pct=historical_import_dependency_pct,
                planned_additions_nameplate_mw_through_2030=additions_2030,
                planned_retirements_nameplate_mw_through_2030=retirements_2030,
                planned_nameplate_delta_mw=planned_delta_mw,
                planned_retirements_status=("reported" if planned_retirements_available else "not_assessable_source_does_not_publish_future_retirements"),
                exposure_level=_exposure_level(peak_growth_pct, historical_import_dependency_pct),
                allocation_rule=str(allocation["allocation_rule"]),
                source_manifest_ids=source_manifest_ids,
            )
        )

    rows = sorted(rows, key=lambda row: (row.scenario_id, -row.ai_incremental_peak_mw, row.ba_code))
    summary = _build_summary(rows, scenario_summary_rows)
    waterfall = _build_waterfall(rows)

    output_dir.mkdir(parents=True, exist_ok=True)
    exposure_json = output_dir / "v4_ba_year_exposure.json"
    exposure_csv = output_dir / "v4_ba_year_exposure.csv"
    summary_json = output_dir / "v4_exposure_summary.json"
    waterfall_json = output_dir / "v4_exposure_waterfall.json"
    waterfall_csv = output_dir / "v4_exposure_waterfall.csv"
    report_md = output_dir / "v4_deterministic_exposure.md"

    payload = [row.as_dict() for row in rows]
    exposure_json.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    with exposure_csv.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(payload[0]))
        writer.writeheader()
        writer.writerows(payload)

    summary_json.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    waterfall_json.write_text(json.dumps(waterfall, indent=2) + "\n", encoding="utf-8")
    with waterfall_csv.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(waterfall[0]))
        writer.writeheader()
        writer.writerows(waterfall)
    report_md.write_text(_render_markdown(rows, summary), encoding="utf-8")

    return {
        "database": str(database_path),
        "baseline_metrics_path": str(baseline_metrics_path),
        "allocation_scenarios_path": str(allocation_scenarios_path),
        "scenario_count": len(summary),
        "exposure_rows": len(rows),
        "exposure_json": str(exposure_json),
        "exposure_csv": str(exposure_csv),
        "summary_json": str(summary_json),
        "waterfall_json": str(waterfall_json),
        "waterfall_csv": str(waterfall_csv),
        "report_md": str(report_md),
    }


def _latest_rows_by_ba(rows: list[dict[str, object]]) -> dict[str, dict[str, object]]:
    latest: dict[str, dict[str, object]] = {}
    for row in rows:
        ba_code = str(row["ba_code"])
        year = int(row["year"])
        if ba_code not in latest or year > int(latest[ba_code]["year"]):
            latest[ba_code] = row
    return latest


def _target_manifest_id(connection: sqlite3.Connection) -> str:
    row = connection.execute(
        """
        SELECT source_manifest_id
        FROM company_capacity_target
        WHERE target_year = 2030
        ORDER BY source_manifest_id
        LIMIT 1
        """
    ).fetchone()
    if row is None:
        raise ValueError("The 2030 company target is missing; run normalize-v4 first")
    return str(row["source_manifest_id"])


def _generator_manifest_id(connection: sqlite3.Connection) -> str:
    row = connection.execute(
        """
        SELECT source_manifest_id
        FROM generator_vintage
        WHERE source_vintage = '2026-05'
        ORDER BY source_manifest_id
        LIMIT 1
        """
    ).fetchone()
    if row is None:
        raise ValueError("The 2026-05 generator vintage is missing; run normalize-v4 first")
    return str(row["source_manifest_id"])


def _planned_nameplate_through_2030(
    connection: sqlite3.Connection,
) -> tuple[dict[str, float], dict[str, float], bool]:
    additions = {
        str(row["ba_code"]): float(row["nameplate_mw"])
        for row in connection.execute(
            """
            SELECT ba_code, SUM(COALESCE(nameplate_mw, 0.0)) AS nameplate_mw
            FROM generator_vintage
            WHERE source_vintage = '2026-05'
              AND generator_status = 'proposed'
              AND ba_code IS NOT NULL
              AND planned_operating_date IS NOT NULL
              AND planned_operating_date > '2026-05-01T00:00:00+00:00'
              AND CAST(substr(planned_operating_date, 1, 4) AS INTEGER) <= 2030
            GROUP BY ba_code
            """
        ).fetchall()
    }
    retirement_rows = connection.execute(
            """
            SELECT ba_code, SUM(COALESCE(nameplate_mw, 0.0)) AS nameplate_mw
            FROM generator_vintage
            WHERE source_vintage = '2026-05'
              AND ba_code IS NOT NULL
              AND retirement_date > '2026-05-01T00:00:00+00:00'
              AND CAST(substr(retirement_date, 1, 4) AS INTEGER) <= 2030
            GROUP BY ba_code
            """
        ).fetchall()
    retirements = {str(row["ba_code"]): float(row["nameplate_mw"]) for row in retirement_rows}
    return additions, retirements, bool(retirement_rows)


def _hourly_manifest_ids_by_ba_year(connection: sqlite3.Connection) -> dict[tuple[str, int], tuple[str, ...]]:
    rows = connection.execute(
        """
        SELECT
          ba_code,
          CAST(substr(interval_end_local, 1, 4) AS INTEGER) AS year,
          source_manifest_id
        FROM ba_hourly_balance
        GROUP BY ba_code, year, source_manifest_id
        ORDER BY ba_code, year, source_manifest_id
        """
    ).fetchall()
    grouped: dict[tuple[str, int], list[str]] = {}
    for row in rows:
        key = (str(row["ba_code"]), int(row["year"]))
        grouped.setdefault(key, []).append(str(row["source_manifest_id"]))
    return {key: tuple(value) for key, value in grouped.items()}


def _peak_generation_reference_mw(row: dict[str, object]) -> float | None:
    ratio = row.get("peak_hour_net_generation_to_demand_ratio")
    peak = row.get("annual_peak_demand_mw")
    if ratio is None or peak is None:
        return None
    return float(ratio) * float(peak)


def _ratio_or_none(numerator: float | None, denominator: float | None, *, scale: float = 1.0) -> float | None:
    if numerator is None or denominator in (None, 0):
        return None
    return float(numerator) / float(denominator) * scale


def _optional_float(value: object) -> float | None:
    if value is None:
        return None
    return float(value)


def _exposure_level(peak_growth_pct: float | None, import_dependence_pct: float | None) -> str:
    growth = peak_growth_pct or 0.0
    imports = import_dependence_pct or 0.0
    if growth >= 25.0 or (growth >= 15.0 and imports >= 25.0) or imports >= 75.0:
        return "high"
    if growth >= 10.0 or imports >= 40.0:
        return "elevated"
    if growth >= 5.0 or imports >= 20.0:
        return "moderate"
    return "low"


def _load_allocation_summary(allocation_scenarios_path: Path) -> list[dict[str, object]]:
    summary_path = allocation_scenarios_path.with_name("v4_allocation_scenario_summary.json")
    if not summary_path.exists():
        return []
    return json.loads(summary_path.read_text(encoding="utf-8"))


def _build_summary(rows: list[V4ExposureRow], allocation_summary_rows: list[dict[str, object]]) -> list[dict[str, object]]:
    by_scenario: dict[str, list[V4ExposureRow]] = {}
    for row in rows:
        by_scenario.setdefault(row.scenario_id, []).append(row)
    allocation_lookup = {str(row["scenario_id"]): row for row in allocation_summary_rows}
    summary: list[dict[str, object]] = []
    scenario_ids = sorted(set(by_scenario) | set(allocation_lookup))
    for scenario_id in scenario_ids:
        scenario_rows = by_scenario.get(scenario_id, [])
        counts: dict[str, int] = {}
        for row in scenario_rows:
            counts[row.exposure_level] = counts.get(row.exposure_level, 0) + 1
        allocation_summary = allocation_lookup.get(scenario_id, {})
        scenario_classification = (
            scenario_rows[0].scenario_classification
            if scenario_rows
            else str(allocation_summary.get("classification", "unknown"))
        )
        summary.append(
            {
                "scenario_id": scenario_id,
                "scenario_classification": scenario_classification,
                "ba_count": len(scenario_rows),
                "allocated_incremental_peak_mw": round(sum(row.ai_incremental_peak_mw for row in scenario_rows), 6),
                "baseline_peak_mw_sum": round(sum(row.baseline_peak_mw for row in scenario_rows), 6),
                "scenario_peak_mw_sum": round(sum(row.scenario_peak_mw for row in scenario_rows), 6),
                "average_peak_growth_pct": round(sum((row.peak_growth_pct or 0.0) for row in scenario_rows) / len(scenario_rows), 6)
                if scenario_rows
                else None,
                "average_import_dependency_pct": round(sum((row.historical_import_dependency_pct or 0.0) for row in scenario_rows) / len(scenario_rows), 6)
                if scenario_rows
                else None,
                "unallocated_or_geographically_unknown_mw": _optional_float(allocation_summary.get("unallocated_or_geographically_unknown_mw")),
                "exposure_level_counts": counts,
            }
        )
    return summary


def _build_waterfall(rows: list[V4ExposureRow]) -> list[dict[str, object]]:
    waterfall: list[dict[str, object]] = []
    for row in rows:
        waterfall.append(
            {
                "scenario_id": row.scenario_id,
                "ba_code": row.ba_code,
                "baseline_reference_year": row.baseline_reference_year,
                "baseline_peak_mw": row.baseline_peak_mw,
                "ai_incremental_peak_mw": row.ai_incremental_peak_mw,
                "scenario_peak_mw": row.scenario_peak_mw,
                "historical_net_import_mw": row.historical_net_import_mw,
                "planned_additions_nameplate_mw_through_2030": row.planned_additions_nameplate_mw_through_2030,
                "planned_retirements_nameplate_mw_through_2030": row.planned_retirements_nameplate_mw_through_2030,
                "planned_nameplate_delta_mw": row.planned_nameplate_delta_mw,
                "planned_retirements_status": row.planned_retirements_status,
                "exposure_level": row.exposure_level,
            }
        )
    return waterfall


def _render_markdown(rows: list[V4ExposureRow], summary: list[dict[str, object]]) -> str:
    top_rows = sorted(rows, key=lambda row: ((row.peak_growth_pct or 0.0), (row.historical_import_dependency_pct or 0.0)), reverse=True)[:12]
    lines = [
        "# V4 Deterministic Exposure Screen",
        "",
        "These rows are descriptive BA-level exposure results for 2030 scenario allocations. They are not reserve margin, firm capacity, transfer capability, adequacy, or blackout-probability results.",
        "",
        "## Declared exposure thresholds",
        "",
        "- `high`: peak growth >= 25%, or peak growth >= 15% with import dependence >= 25%, or import dependence >= 75%",
        "- `elevated`: peak growth >= 10% or import dependence >= 40%",
        "- `moderate`: peak growth >= 5% or import dependence >= 20%",
        "- `low`: otherwise",
        "",
        "## Scenario summary",
        "",
    ]
    lines.extend(
        f"- {row['scenario_id']}: {row['ba_count']} BA rows, average peak growth {_format_metric(row['average_peak_growth_pct'], suffix='%')}, average import dependence {_format_metric(row['average_import_dependency_pct'], suffix='%')}"
        for row in summary
    )
    lines.extend(
        [
            "",
            "## Highest descriptive exposure rows",
            "",
        ]
    )
    lines.extend(
        f"- {row.scenario_id} / {row.ba_code}: baseline {row.baseline_peak_mw:,.0f} MW, AI increment {row.ai_incremental_peak_mw:,.0f} MW, peak growth {(row.peak_growth_pct or 0.0):.2f}%, import dependence {(row.historical_import_dependency_pct or 0.0):.2f}%, level `{row.exposure_level}`"
        for row in top_rows
    )
    return "\n".join(lines) + "\n"


def _format_metric(value: object, *, suffix: str = "") -> str:
    if value is None:
        return "n/a"
    return f"{float(value):.2f}{suffix}"
