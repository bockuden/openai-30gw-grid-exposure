"""Phase 8 ISO-NE deterministic adequacy screening.

The calculation retains the native ISO-NE FCA qualified-capacity and net-ICR
measures.  A large-load increment is translated to a *derived* incremental
requirement using the published period's net-ICR-to-CELT-peak ratio.  This is a
transparent screening device, not an ISO-NE capacity requirement calculation.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import csv
import json
from pathlib import Path
import sqlite3


@dataclass(frozen=True, slots=True)
class V3AdequacyRow:
    target_year: int
    scenario_id: str
    scenario_classification: str
    status: str
    fca_number: int | None
    capacity_commitment_period: str | None
    celt_forecast_vintage: str
    baseline_summer_peak_mw: float
    incremental_large_load_mw: float | None
    official_qualified_capacity_mw: float | None
    official_net_icr_mw: float | None
    implied_requirement_per_peak_mw: float | None
    derived_incremental_requirement_mw: float | None
    adjusted_requirement_mw: float | None
    baseline_surplus_mw: float | None
    adjusted_surplus_mw: float | None
    baseline_margin_pct: float | None
    adjusted_margin_pct: float | None
    margin_delta_percentage_points: float | None
    target_shortfall_mw: float | None
    assessment_note: str


def run_phase8_adequacy(
    database_path: Path,
    output_dir: Path,
    *,
    forecast_vintage: str = "2026",
    analysis_snapshot_id: str = "v3-analysis-2026-07-13-qc1",
) -> dict:
    """Write V3 scenario screening results without claiming an official finding."""

    connection = sqlite3.connect(database_path)
    connection.row_factory = sqlite3.Row
    snapshot = connection.execute(
        "SELECT reconciliation_status FROM analysis_snapshot WHERE analysis_snapshot_id = ?",
        (analysis_snapshot_id,),
    ).fetchone()
    if snapshot is None:
        raise ValueError(f"missing analysis snapshot {analysis_snapshot_id!r}")
    rows = _build_rows(connection, forecast_vintage, snapshot["reconciliation_status"])
    connection.close()
    paths = _write_outputs(output_dir, rows, forecast_vintage, analysis_snapshot_id, snapshot["reconciliation_status"])
    return {
        "analysis_snapshot_id": analysis_snapshot_id,
        "reconciliation_status": snapshot["reconciliation_status"],
        "forecast_vintage": forecast_vintage,
        "row_count": len(rows),
        "assessable_rows": sum(row.status == "screening_only" for row in rows),
        "not_assessable_rows": sum(row.status == "not_assessable" for row in rows),
        "outputs": {name: str(path) for name, path in paths.items()},
    }


def _build_rows(connection: sqlite3.Connection, forecast_vintage: str, reconciliation_status: str) -> list[V3AdequacyRow]:
    peaks = {
        row["target_year"]: float(row["peak_mw"])
        for row in connection.execute(
            """SELECT target_year, peak_mw FROM celt_peak_forecast
               WHERE forecast_vintage = ? AND season = 'summer' AND forecast_case = 'net_peak'
                 AND target_year BETWEEN 2026 AND 2030""",
            (forecast_vintage,),
        )
    }
    if set(peaks) != set(range(2026, 2031)):
        raise ValueError("Phase 8 requires the selected CELT vintage to contain summer peaks for 2026-2030")
    ledgers = {
        row["ccp_start_year"]: row
        for row in connection.execute(
            """WITH obligation AS (
                   SELECT fca_number, capacity_commitment_period, SUM(cso_mw) AS qualified_mw
                   FROM fca_capacity_obligation
                   WHERE obligation_stage = 'FCA_qualified_capacity'
                   GROUP BY fca_number, capacity_commitment_period
               )
               SELECT p.ccp_start_year, p.fca_number, p.capacity_commitment_period,
                      o.qualified_mw, i.net_icr_mw
               FROM capacity_period_map p
               JOIN obligation o ON o.fca_number = p.fca_number
                    AND o.capacity_commitment_period = p.capacity_commitment_period
               JOIN icr_related_values i ON i.fca_number = p.fca_number
                    AND i.capacity_commitment_period = p.capacity_commitment_period
               WHERE i.calculation_stage = 'FCA' AND i.region_id = 'ISO_NE_SYSTEM'
                 AND p.ccp_start_year BETWEEN 2026 AND 2030"""
        )
    }
    load_rows = connection.execute(
        """SELECT scenario_id, classification, target_year, incremental_peak_mw
           FROM large_load_assumption WHERE region_id = 'ISO_NE_SYSTEM'
           ORDER BY scenario_id, target_year"""
    ).fetchall()
    scenarios: dict[str, dict[int, sqlite3.Row]] = {}
    for row in load_rows:
        scenarios.setdefault(row["scenario_id"], {})[row["target_year"]] = row

    output: list[V3AdequacyRow] = []
    for scenario_id, loads_by_year in scenarios.items():
        classification = next(iter(loads_by_year.values()))["classification"]
        for year in range(2026, 2031):
            load = loads_by_year.get(year)
            ledger = ledgers.get(year)
            if load is None:
                output.append(_not_assessable(year, scenario_id, classification, forecast_vintage, peaks[year], "No published annual large-load value exists for this scenario-year."))
                continue
            if ledger is None:
                output.append(_not_assessable(year, scenario_id, classification, forecast_vintage, peaks[year], "No matching published FCA qualified-capacity and net-ICR period is in the frozen V3 snapshot."))
                continue
            qualified = float(ledger["qualified_mw"])
            net_icr = float(ledger["net_icr_mw"])
            ratio = net_icr / peaks[year]
            incremental_requirement = float(load["incremental_peak_mw"]) * ratio
            adjusted_requirement = net_icr + incremental_requirement
            baseline_surplus = qualified - net_icr
            adjusted_surplus = qualified - adjusted_requirement
            baseline_margin = baseline_surplus / net_icr * 100.0
            adjusted_margin = adjusted_surplus / adjusted_requirement * 100.0
            # The snapshot is deliberately accepted_with_exclusions. Retain the arithmetic,
            # but never elevate it to an adequacy conclusion.
            status = "screening_only" if reconciliation_status == "accepted" else "not_assessable"
            output.append(V3AdequacyRow(
                target_year=year, scenario_id=scenario_id, scenario_classification=classification,
                status=status, fca_number=int(ledger["fca_number"]), capacity_commitment_period=ledger["capacity_commitment_period"],
                celt_forecast_vintage=forecast_vintage, baseline_summer_peak_mw=peaks[year],
                incremental_large_load_mw=float(load["incremental_peak_mw"]), official_qualified_capacity_mw=qualified,
                official_net_icr_mw=net_icr, implied_requirement_per_peak_mw=ratio,
                derived_incremental_requirement_mw=incremental_requirement, adjusted_requirement_mw=adjusted_requirement,
                baseline_surplus_mw=baseline_surplus, adjusted_surplus_mw=adjusted_surplus,
                baseline_margin_pct=baseline_margin, adjusted_margin_pct=adjusted_margin,
                margin_delta_percentage_points=adjusted_margin - baseline_margin,
                target_shortfall_mw=max(0.0, -adjusted_surplus),
                assessment_note=("Arithmetic is a derived screening only; the frozen analysis snapshot is "
                                 f"{reconciliation_status}, not accepted for an adequacy conclusion."),
            ))
    return sorted(output, key=lambda row: (row.scenario_id, row.target_year))


def _not_assessable(year: int, scenario_id: str, classification: str, vintage: str, peak: float, note: str) -> V3AdequacyRow:
    return V3AdequacyRow(year, scenario_id, classification, "not_assessable", None, None, vintage, peak, None,
                         None, None, None, None, None, None, None, None, None, None, None, note)


def _write_outputs(output_dir: Path, rows: list[V3AdequacyRow], vintage: str, snapshot_id: str, reconciliation: str) -> dict[str, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = output_dir / "v3_adequacy_scenarios.csv"
    json_path = output_dir / "v3_adequacy_scenarios.json"
    report_path = output_dir / "v3_adequacy_scenarios.md"
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(V3AdequacyRow.__dataclass_fields__))
        writer.writeheader(); writer.writerows(asdict(row) for row in rows)
    payload = {"analysis_snapshot_id": snapshot_id, "reconciliation_status": reconciliation, "forecast_vintage": vintage, "rows": [asdict(row) for row in rows]}
    json_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    report_path.write_text(_render_report(rows, snapshot_id, reconciliation), encoding="utf-8")
    return {"csv": csv_path, "json": json_path, "report": report_path}


def _render_report(rows: list[V3AdequacyRow], snapshot_id: str, reconciliation: str) -> str:
    lines = ["# V3 Deterministic Adequacy Screening", "", "## Status", "",
             f"Analysis snapshot: `{snapshot_id}` (`{reconciliation}`).", "",
             "Every row is `not_assessable` as an adequacy conclusion: the frozen snapshot was accepted with exclusions, not accepted for adequacy arithmetic. The displayed calculations are an audit-friendly screening sensitivity.", "",
             "## Method", "",
             "For an available FCA period, `derived incremental requirement = incremental large-load MW * (official net ICR / matching CELT summer peak)`. This preserves the published period's requirement-to-peak relationship; it does not reproduce ISO-NE's ICR process.", "",
             "## Scenario results", "",
             "| Year | Scenario | Class | Status | FCA | Large load MW | Qualified MW | Net ICR MW | Derived requirement add MW | Adjusted surplus MW | Margin change pp |", "|---:|---|---|---|---:|---:|---:|---:|---:|---:|---:|"]
    for row in rows:
        show = lambda value: "n/a" if value is None else f"{value:,.1f}"
        lines.append(f"| {row.target_year} | {row.scenario_id} | {row.scenario_classification} | {row.status} | {row.fca_number or 'n/a'} | {show(row.incremental_large_load_mw)} | {show(row.official_qualified_capacity_mw)} | {show(row.official_net_icr_mw)} | {show(row.derived_incremental_requirement_mw)} | {show(row.adjusted_surplus_mw)} | {show(row.margin_delta_percentage_points)} |")
    lines += ["", "## Interpretation boundary", "", "- A zero near-term large-load increment is a source-backed project-timing statement, not a statement that no generation is planned.", "- The 2028-2030 large-load paths are derived or sensitivity-only. The frozen snapshot lacks matching later FCA/net-ICR periods, so no adequacy result is emitted for them.", "- A small MW increment can be small relative to total qualified capacity yet material relative to the remaining surplus. This report displays both quantities rather than presuming either outcome.", ""]
    return "\n".join(lines)
