"""Leakage-safe V3 demand backtests against preserved ISO-NE CELT vintages."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime, time
from pathlib import Path
import csv
import json
import sqlite3
from statistics import mean
from typing import Iterable, Sequence

from grid_stress_test.models.peak_demand import (
    SeasonName,
    error_metrics,
    extract_season_peaks,
    forecast_peak,
    season_bounds,
)

MODEL_IDS = ("official_celt", "naive_last_season", "seasonal_mean", "linear_trend")
PROXY_OUTCOME_STATUS = "proxy_only_eia930_seasonal_peak"
CUTOFF_BASIS = "registry_published_on_end_of_day_utc"


@dataclass(frozen=True, slots=True)
class OfficialForecast:
    forecast_vintage: str
    source_manifest_id: str
    published_on: date
    season: SeasonName
    target_season_year: int
    peak_mw: float
    peak_definition: str


@dataclass(frozen=True, slots=True)
class V3DemandBacktestRow:
    evaluator_id: str
    evaluator_class: str
    forecast_vintage: str
    official_source_manifest_id: str
    official_published_on: str
    cutoff_utc: str
    cutoff_basis: str
    season: SeasonName
    target_season_year: int
    forecast_peak_mw: float | None
    forecast_peak_definition: str
    comparison_status: str
    outcome_bridge_status: str
    actual_proxy_peak_mw: float | None
    actual_proxy_peak_interval_end_utc: str | None
    actual_proxy_coverage_ratio: float | None
    error_mw: float | None
    absolute_error_mw: float | None
    absolute_pct_error: float | None
    peak_timing_error_hours: float | None
    training_observation_count: int | None
    notes: str | None


def run_v3_demand_backtest(
    database_path: Path,
    *,
    registry_path: Path = Path("configs/v3_source_registry.json"),
    forecast_vintages: Sequence[str] = ("2023", "2024"),
    min_coverage_ratio: float = 0.98,
) -> tuple[list[V3DemandBacktestRow], dict]:
    """Evaluate V3 demand vintages without allowing post-cutoff leakage."""

    hourly_records = _load_hourly_demand_records(database_path)
    if not hourly_records:
        raise ValueError("no V3 hourly demand rows; run normalize-v3 first")
    actual_by_key = {
        (peak.season, peak.season_year): peak
        for peak in extract_season_peaks(hourly_records, min_coverage_ratio=min_coverage_ratio)
    }
    max_observed_interval_end_utc = max(record.interval_end_utc for record in hourly_records)
    official_forecasts = _load_official_forecasts(
        database_path,
        registry_path=registry_path,
        forecast_vintages=forecast_vintages,
    )

    rows: list[V3DemandBacktestRow] = []
    pre_cutoff_excluded = 0
    missing_proxy_outcome = 0
    baseline_unavailable = 0
    eligible_target_count = 0
    completed_target_count = 0
    post_observation_window_excluded = 0

    for official in official_forecasts:
        cutoff_utc = _cutoff_from_published_on(official.published_on)
        target_start_utc, target_end_utc = season_bounds(official.season, official.target_season_year)
        if target_start_utc <= cutoff_utc:
            pre_cutoff_excluded += 1
            continue
        if target_end_utc > max_observed_interval_end_utc:
            post_observation_window_excluded += 1
            continue
        eligible_target_count += 1
        actual = actual_by_key.get((official.season, official.target_season_year))
        if actual is None:
            missing_proxy_outcome += 1
            comparison_status = "missing_proxy_outcome"
        else:
            completed_target_count += 1
            comparison_status = "complete_proxy_only"
        rows.append(_official_row(official, cutoff_utc=cutoff_utc, actual=actual, comparison_status=comparison_status))
        for model_id in MODEL_IDS[1:]:
            try:
                baseline = forecast_peak(
                    model_id,
                    season=official.season,
                    target_season_year=official.target_season_year,
                    history=actual_by_key.values(),
                    training_cutoff_utc=cutoff_utc,
                )
            except ValueError as exc:
                baseline_unavailable += 1
                rows.append(
                    V3DemandBacktestRow(
                        evaluator_id=model_id,
                        evaluator_class="baseline_model",
                        forecast_vintage=official.forecast_vintage,
                        official_source_manifest_id=official.source_manifest_id,
                        official_published_on=official.published_on.isoformat(),
                        cutoff_utc=cutoff_utc.isoformat(),
                        cutoff_basis=CUTOFF_BASIS,
                        season=official.season,
                        target_season_year=official.target_season_year,
                        forecast_peak_mw=None,
                        forecast_peak_definition="EIA-930 seasonal proxy baseline",
                        comparison_status="baseline_unavailable",
                        outcome_bridge_status=PROXY_OUTCOME_STATUS,
                        actual_proxy_peak_mw=actual.peak_demand_mw if actual else None,
                        actual_proxy_peak_interval_end_utc=actual.peak_interval_end_utc.isoformat() if actual else None,
                        actual_proxy_coverage_ratio=actual.coverage_ratio if actual else None,
                        error_mw=None,
                        absolute_error_mw=None,
                        absolute_pct_error=None,
                        peak_timing_error_hours=None,
                        training_observation_count=None,
                        notes=str(exc),
                    )
                )
                continue
            rows.append(
                _baseline_row(
                    model_id,
                    official=official,
                    cutoff_utc=cutoff_utc,
                    forecast_peak_mw=baseline.predicted_peak_mw,
                    predicted_peak_interval_end_utc=baseline.predicted_peak_interval_end_utc,
                    training_observation_count=baseline.training_observation_count,
                    actual=actual,
                    comparison_status=comparison_status,
                )
            )

    summary = summarize_v3_demand_backtest(
        rows,
        forecast_vintages=forecast_vintages,
        eligible_target_count=eligible_target_count,
        completed_target_count=completed_target_count,
        pre_cutoff_excluded=pre_cutoff_excluded,
        missing_proxy_outcome=missing_proxy_outcome,
        baseline_unavailable=baseline_unavailable,
        post_observation_window_excluded=post_observation_window_excluded,
        min_coverage_ratio=min_coverage_ratio,
    )
    return rows, summary


def summarize_v3_demand_backtest(
    rows: Iterable[V3DemandBacktestRow],
    *,
    forecast_vintages: Sequence[str],
    eligible_target_count: int,
    completed_target_count: int,
    pre_cutoff_excluded: int,
    missing_proxy_outcome: int,
    baseline_unavailable: int,
    post_observation_window_excluded: int,
    min_coverage_ratio: float,
) -> dict:
    """Aggregate complete proxy-only comparisons and surface missing information."""

    row_list = list(rows)
    grouped: dict[tuple[str, SeasonName], list[V3DemandBacktestRow]] = {}
    for row in row_list:
        if row.comparison_status != "complete_proxy_only" or row.forecast_peak_mw is None or row.actual_proxy_peak_mw is None:
            continue
        grouped.setdefault((row.evaluator_id, row.season), []).append(row)

    metric_rows: list[dict[str, float | int | str]] = []
    for (evaluator_id, season), group in sorted(grouped.items()):
        metrics = error_metrics(
            (row.actual_proxy_peak_mw for row in group),
            (row.forecast_peak_mw for row in group),
        )
        timing_errors = [row.peak_timing_error_hours for row in group if row.peak_timing_error_hours is not None]
        metric_rows.append(
            {
                "evaluator_id": evaluator_id,
                "season": season,
                "comparison_count": len(group),
                **metrics,
                "mean_peak_timing_error_hours": mean(timing_errors) if timing_errors else None,
            }
        )

    return {
        "study_boundary": "ISO_NE_SYSTEM",
        "forecast_vintages": list(forecast_vintages),
        "cutoff_basis": CUTOFF_BASIS,
        "outcome_bridge_status": PROXY_OUTCOME_STATUS,
        "min_coverage_ratio": min_coverage_ratio,
        "eligibility": {
            "eligible_official_targets": eligible_target_count,
            "completed_proxy_targets": completed_target_count,
            "proxy_target_coverage_ratio": (
                completed_target_count / eligible_target_count if eligible_target_count else None
            ),
            "pre_cutoff_excluded_targets": pre_cutoff_excluded,
            "post_observation_window_excluded_targets": post_observation_window_excluded,
            "missing_proxy_outcomes": missing_proxy_outcome,
            "baseline_unavailable_rows": baseline_unavailable,
        },
        "decision": {
            "status": "accepted_with_proxy_only_exclusions",
            "statement": (
                "Leakage-safe demand backtest is complete for preserved CELT vintages "
                "against EIA-930 seasonal proxy outcomes. It is not yet an adequacy-grade "
                "official-vs-official validation."
            ),
        },
        "metrics": metric_rows,
        "limitations": [
            "Official CELT seasonal peaks and EIA-930 seasonal proxy outcomes remain different published measures.",
            "Cutoffs use registry published_on dates at end-of-day UTC because the frozen registry records dates, not intraday publication timestamps.",
            "Targets without a full post-cutoff EIA proxy outcome remain missing rather than imputed.",
        ],
    }


def write_v3_demand_backtest_outputs(
    rows: Iterable[V3DemandBacktestRow],
    summary: dict,
    *,
    output_dir: Path = Path("reports/tables"),
) -> tuple[Path, Path, Path]:
    """Write V3 demand-backtest outputs for repository-friendly review."""

    row_list = list(rows)
    output_dir.mkdir(parents=True, exist_ok=True)
    predictions_path = output_dir / "v3_demand_backtest_rows.csv"
    summary_path = output_dir / "v3_demand_backtest_summary.json"
    report_path = output_dir / "v3_demand_backtest.md"
    with predictions_path.open("w", newline="", encoding="utf-8") as handle:
        fieldnames = list(asdict(row_list[0]).keys()) if row_list else list(V3DemandBacktestRow.__dataclass_fields__)
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(asdict(row) for row in row_list)
    summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    report_path.write_text(_render_markdown_report(summary), encoding="utf-8")
    return predictions_path, summary_path, report_path


def write_v3_mae_chart(
    summary: dict,
    *,
    path: Path = Path("reports/figures/v3_demand_backtest_mae.svg"),
) -> Path:
    """Write a simple SVG MAE comparison for complete proxy-only rows."""

    metrics = summary["metrics"]
    if not metrics:
        raise ValueError("cannot chart V3 demand backtest without complete metrics")
    path.parent.mkdir(parents=True, exist_ok=True)
    maximum = max(float(row["mae_mw"]) for row in metrics)
    width, left, row_height = 980, 320, 42
    height = 70 + row_height * len(metrics)
    colors = {
        "summer": "#e07a5f",
        "winter": "#457b9d",
    }
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<style>text{font-family:Arial,sans-serif;fill:#263238}.title{font-size:18px;font-weight:bold}.label{font-size:13px}.value{font-size:12px}</style>',
        '<rect width="100%" height="100%" fill="#ffffff"/><text x="24" y="30" class="title">ISO-NE V3 demand backtest: proxy MAE vs EIA seasonal outcomes</text>',
    ]
    for index, row in enumerate(metrics):
        y = 52 + index * row_height
        mae = float(row["mae_mw"])
        bar_width = 0 if maximum == 0 else 610 * mae / maximum
        label = f'{row["season"]} | {row["evaluator_id"]}'
        parts.extend(
            (
                f'<text x="24" y="{y + 16}" class="label">{label}</text>',
                f'<rect x="{left}" y="{y}" width="610" height="22" fill="#edf1f2"/>',
                f'<rect x="{left}" y="{y}" width="{bar_width:.1f}" height="22" fill="{colors[str(row["season"])]}"/>',
                f'<text x="{left + 620}" y="{y + 16}" class="value">{mae:,.0f} MW</text>',
            )
        )
    parts.append("</svg>")
    path.write_text("".join(parts), encoding="utf-8")
    return path


def _render_markdown_report(summary: dict) -> str:
    lines = [
        "# V3 Demand Backtest",
        "",
        "## Decision",
        "",
        summary["decision"]["statement"],
        "",
        "## Coverage",
        "",
        f'- Forecast vintages: {", ".join(summary["forecast_vintages"])}',
        f'- Eligible official targets: {summary["eligibility"]["eligible_official_targets"]}',
        f'- Completed proxy targets: {summary["eligibility"]["completed_proxy_targets"]}',
        f'- Proxy coverage ratio: {summary["eligibility"]["proxy_target_coverage_ratio"]:.2%}' if summary["eligibility"]["proxy_target_coverage_ratio"] is not None else "- Proxy coverage ratio: n/a",
        f'- Pre-cutoff excluded targets: {summary["eligibility"]["pre_cutoff_excluded_targets"]}',
        f'- Post-observation-window excluded targets: {summary["eligibility"]["post_observation_window_excluded_targets"]}',
        f'- Missing proxy outcomes: {summary["eligibility"]["missing_proxy_outcomes"]}',
        f'- Baseline unavailable rows: {summary["eligibility"]["baseline_unavailable_rows"]}',
        "",
        "## Metrics",
        "",
        "| Evaluator | Season | N | MAE MW | RMSE MW | MAPE | Bias MW | Mean timing error hours |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for row in summary["metrics"]:
        timing = "n/a" if row["mean_peak_timing_error_hours"] is None else f'{float(row["mean_peak_timing_error_hours"]):.1f}'
        lines.append(
            f'| {row["evaluator_id"]} | {row["season"]} | {row["comparison_count"]} | '
            f'{float(row["mae_mw"]):,.1f} | {float(row["rmse_mw"]):,.1f} | '
            f'{float(row["mape_pct"]):.2f}% | {float(row["bias_mw"]):,.1f} | {timing} |'
        )
    lines.extend(
        [
            "",
            "## Limitations",
            "",
            *[f"- {item}" for item in summary["limitations"]],
            "",
        ]
    )
    return "\n".join(lines)


def _load_hourly_demand_records(database_path: Path) -> list:
    with sqlite3.connect(database_path) as connection:
        rows = connection.execute(
            """
            SELECT respondent, interval_end_local, interval_end_utc, reporting_timezone, demand_mw, source_manifest_id
            FROM hourly_system_demand
            ORDER BY interval_end_utc
            """
        ).fetchall()
    from grid_stress_test.contracts.models import HourlyDemandRecord

    return [
        HourlyDemandRecord(
            ba_code=row[0],
            interval_end_local=datetime.fromisoformat(row[1]),
            interval_end_utc=datetime.fromisoformat(row[2]),
            reporting_timezone=row[3],
            demand_mw=row[4],
            source_manifest_id=row[5],
        )
        for row in rows
    ]


def _load_official_forecasts(
    database_path: Path,
    *,
    registry_path: Path,
    forecast_vintages: Sequence[str],
) -> list[OfficialForecast]:
    published_by_artifact = _load_published_dates(registry_path)
    query = """
        SELECT c.forecast_vintage, c.source_manifest_id, c.season, c.target_year, c.peak_mw, c.peak_definition, s.artifact_id
        FROM celt_peak_forecast c
        JOIN source_manifest s ON s.source_manifest_id = c.source_manifest_id
        WHERE c.forecast_case = 'net_peak'
        ORDER BY c.forecast_vintage, c.season, c.target_year
    """
    output: list[OfficialForecast] = []
    with sqlite3.connect(database_path) as connection:
        for row in connection.execute(query).fetchall():
            if row[0] not in forecast_vintages:
                continue
            published_on = published_by_artifact.get(row[6])
            if published_on is None:
                raise ValueError(f"cannot establish published_on for artifact {row[6]!r}")
            output.append(
                OfficialForecast(
                    forecast_vintage=row[0],
                    source_manifest_id=row[1],
                    published_on=published_on,
                    season=row[2],
                    target_season_year=row[3],
                    peak_mw=row[4],
                    peak_definition=row[5],
                )
            )
    return output


def _load_published_dates(registry_path: Path) -> dict[str, date]:
    registry = json.loads(Path(registry_path).read_text(encoding="utf-8"))
    output: dict[str, date] = {}
    for artifact in registry["artifacts"]:
        published_on = artifact.get("published_on")
        if published_on:
            output[artifact["id"]] = date.fromisoformat(published_on)
    return output


def _cutoff_from_published_on(published_on: date) -> datetime:
    return datetime.combine(published_on, time(23, 59, 59), tzinfo=UTC)


def _official_row(
    official: OfficialForecast,
    *,
    cutoff_utc: datetime,
    actual,
    comparison_status: str,
) -> V3DemandBacktestRow:
    forecast_peak_mw = official.peak_mw
    actual_peak_mw = actual.peak_demand_mw if actual else None
    error_mw = None if actual_peak_mw is None else forecast_peak_mw - actual_peak_mw
    absolute_error_mw = None if error_mw is None else abs(error_mw)
    absolute_pct_error = None if actual_peak_mw in (None, 0) else abs(error_mw) / actual_peak_mw * 100
    return V3DemandBacktestRow(
        evaluator_id="official_celt",
        evaluator_class="official_forecast",
        forecast_vintage=official.forecast_vintage,
        official_source_manifest_id=official.source_manifest_id,
        official_published_on=official.published_on.isoformat(),
        cutoff_utc=cutoff_utc.isoformat(),
        cutoff_basis=CUTOFF_BASIS,
        season=official.season,
        target_season_year=official.target_season_year,
        forecast_peak_mw=forecast_peak_mw,
        forecast_peak_definition=official.peak_definition,
        comparison_status=comparison_status,
        outcome_bridge_status=PROXY_OUTCOME_STATUS,
        actual_proxy_peak_mw=actual_peak_mw,
        actual_proxy_peak_interval_end_utc=actual.peak_interval_end_utc.isoformat() if actual else None,
        actual_proxy_coverage_ratio=actual.coverage_ratio if actual else None,
        error_mw=error_mw,
        absolute_error_mw=absolute_error_mw,
        absolute_pct_error=absolute_pct_error,
        peak_timing_error_hours=None,
        training_observation_count=None,
        notes="Official CELT forecast compared against EIA-930 seasonal proxy outcome only.",
    )


def _baseline_row(
    model_id: str,
    *,
    official: OfficialForecast,
    cutoff_utc: datetime,
    forecast_peak_mw: float,
    predicted_peak_interval_end_utc: datetime,
    training_observation_count: int,
    actual,
    comparison_status: str,
) -> V3DemandBacktestRow:
    if actual is None:
        error_mw = None
        absolute_error_mw = None
        absolute_pct_error = None
        peak_timing_error_hours = None
    else:
        error_mw = forecast_peak_mw - actual.peak_demand_mw
        absolute_error_mw = abs(error_mw)
        absolute_pct_error = None if actual.peak_demand_mw == 0 else absolute_error_mw / actual.peak_demand_mw * 100
        peak_timing_error_hours = abs(
            (predicted_peak_interval_end_utc - actual.peak_interval_end_utc).total_seconds()
        ) / 3600
    return V3DemandBacktestRow(
        evaluator_id=model_id,
        evaluator_class="baseline_model",
        forecast_vintage=official.forecast_vintage,
        official_source_manifest_id=official.source_manifest_id,
        official_published_on=official.published_on.isoformat(),
        cutoff_utc=cutoff_utc.isoformat(),
        cutoff_basis=CUTOFF_BASIS,
        season=official.season,
        target_season_year=official.target_season_year,
        forecast_peak_mw=forecast_peak_mw,
        forecast_peak_definition="EIA-930 seasonal proxy baseline",
        comparison_status=comparison_status,
        outcome_bridge_status=PROXY_OUTCOME_STATUS,
        actual_proxy_peak_mw=actual.peak_demand_mw if actual else None,
        actual_proxy_peak_interval_end_utc=actual.peak_interval_end_utc.isoformat() if actual else None,
        actual_proxy_coverage_ratio=actual.coverage_ratio if actual else None,
        error_mw=error_mw,
        absolute_error_mw=absolute_error_mw,
        absolute_pct_error=absolute_pct_error,
        peak_timing_error_hours=peak_timing_error_hours,
        training_observation_count=training_observation_count,
        notes="Baseline uses only completed same-season EIA proxy history at or before cutoff.",
    )
