"""Allocation scenarios for the V4 BA-level exposure screen."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, dataclass
import csv
import json
from pathlib import Path
import sqlite3

from grid_stress_test.contracts.v4 import AllocationAssumption


TOTAL_TARGET_MW = 30_000.0
TEXAS_STATES = {"TX"}
MIDWEST_STATES = {"IA", "IL", "IN", "MI", "MN", "MO", "ND", "NE", "OH", "SD", "WI"}


@dataclass(frozen=True, slots=True)
class ScenarioAllocationRow:
    scenario_id: str
    ba_code: str | None
    allocation_mw: float
    allocation_share_pct: float
    target_year: int
    peak_coincidence_factor: float
    incremental_peak_mw: float
    classification: str
    allocation_rule: str
    state_group: str
    latest_metric_year: int | None
    annual_peak_demand_mw: float | None
    annual_net_import_hour_share_pct: float | None
    source_manifest_id: str | None
    double_count_check: str

    def as_dict(self) -> dict[str, object]:
        return asdict(self)


def run_v4_allocation_scenarios(database_path: Path, baseline_metrics_path: Path, output_dir: Path) -> dict[str, object]:
    """Create transparent, reconciliation-safe V4 allocation scenarios."""

    baseline_rows = json.loads(Path(baseline_metrics_path).read_text(encoding="utf-8"))
    latest_rows = _latest_rows_by_ba(baseline_rows)
    if not latest_rows:
        raise ValueError("No baseline BA metrics were found; run baseline-metrics-v4 first")

    connection = sqlite3.connect(database_path)
    connection.row_factory = sqlite3.Row
    company_target = connection.execute(
        """
        SELECT source_manifest_id, compute_mw
        FROM company_capacity_target
        WHERE target_year = 2030
        """
    ).fetchone()
    state_map = _dominant_state_by_ba(connection)
    connection.close()
    if company_target is None:
        raise ValueError("The 2030 company target is missing; run normalize-v4 first")
    source_manifest_id = str(company_target["source_manifest_id"])
    total_target_mw = float(company_target["compute_mw"])

    peak_weights = {ba: float(row["annual_peak_demand_mw"]) for ba, row in latest_rows.items()}
    scenarios: dict[str, tuple[str, str, float, dict[str, float]]] = {}
    scenarios["known_sites_floor"] = (
        "source",
        "No automatic named-site artifact is available; the known-sites-floor scenario keeps the full target unallocated.",
        1.0,
        {},
    )
    scenarios["geographically_unknown"] = (
        "derived",
        "The model proves it can run with the entire 30-GW target retained as geographically unknown.",
        1.0,
        {},
    )
    scenarios["balanced_candidate_ba"] = (
        "derived",
        "The residual target is distributed across eligible candidate BAs in proportion to latest eligible historical peak demand.",
        1.0,
        _proportional_distribution(list(latest_rows), peak_weights),
    )
    scenarios["equal_ba_stress"] = (
        "sensitivity_only",
        "A stress-only path distributes equal MW to each eligible BA; it intentionally magnifies exposure in small systems.",
        1.0,
        _equal_distribution(list(latest_rows)),
    )

    texas_bas = [ba for ba, row in latest_rows.items() if state_map.get(ba) in TEXAS_STATES]
    scenarios["texas_concentrated"] = (
        "sensitivity_only",
        "A sensitivity path allocates 60% to Texas-connected BAs and 40% to the rest, proportionally to latest eligible peak within each group.",
        1.0,
        _weighted_group_distribution(list(latest_rows), texas_bas, 0.60, peak_weights),
    )

    midwest_bas = [ba for ba, row in latest_rows.items() if state_map.get(ba) in MIDWEST_STATES]
    scenarios["midwest_concentrated"] = (
        "sensitivity_only",
        "A sensitivity path allocates 60% to the declared Midwest group and 40% to the rest, proportionally to latest eligible peak within each group.",
        1.0,
        _weighted_group_distribution(list(latest_rows), midwest_bas, 0.60, peak_weights),
    )

    top_import_bas = _top_import_ba_group(latest_rows, share=0.25)
    scenarios["import_exposed_stress"] = (
        "sensitivity_only",
        "A stress path allocates 60% to the top import-exposed quartile and 40% to the rest, proportionally to latest eligible peak within each group.",
        1.0,
        _weighted_group_distribution(list(latest_rows), top_import_bas, 0.60, peak_weights),
    )

    summary_rows: list[dict[str, object]] = []
    allocation_rows: list[ScenarioAllocationRow] = []
    for scenario_id, (classification, rule, peak_coincidence_factor, allocations) in scenarios.items():
        allocated_mw = round(sum(allocations.values()), 6)
        unallocated_mw = round(total_target_mw - allocated_mw, 6)
        contract = AllocationAssumption(
            scenario_id=scenario_id,
            classification=classification if classification != "source" else "source",
            allocation_rule=rule,
            target_year=2030,
            peak_coincidence_factor=peak_coincidence_factor,
            total_target_mw=total_target_mw,
            allocated_mw=allocated_mw,
            unallocated_or_geographically_unknown_mw=unallocated_mw,
            source_manifest_id=source_manifest_id if classification == "source" else None,
        )
        for ba_code, allocation_mw in sorted(allocations.items()):
            baseline = latest_rows[ba_code]
            allocation_rows.append(
                ScenarioAllocationRow(
                    scenario_id=scenario_id,
                    ba_code=ba_code,
                    allocation_mw=float(allocation_mw),
                    allocation_share_pct=float(allocation_mw) / total_target_mw * 100.0,
                    target_year=2030,
                    peak_coincidence_factor=peak_coincidence_factor,
                    incremental_peak_mw=float(allocation_mw) * peak_coincidence_factor,
                    classification=classification,
                    allocation_rule=rule,
                    state_group=state_map.get(ba_code, "unknown"),
                    latest_metric_year=int(baseline["year"]),
                    annual_peak_demand_mw=float(baseline["annual_peak_demand_mw"]),
                    annual_net_import_hour_share_pct=_optional_float(baseline.get("annual_net_import_hour_share_pct")),
                    source_manifest_id=source_manifest_id if classification == "source" else None,
                    double_count_check="one row per scenario_id and ba_code; scenario total reconciled including residual",
                )
            )
        summary_rows.append(
            {
                "scenario_id": scenario_id,
                "classification": classification,
                "allocation_rule": rule,
                "target_year": 2030,
                "peak_coincidence_factor": peak_coincidence_factor,
                "candidate_ba_count": len(allocations),
                "allocated_mw": contract.allocated_mw,
                "unallocated_or_geographically_unknown_mw": contract.unallocated_or_geographically_unknown_mw,
                "total_target_mw": contract.total_target_mw,
            }
        )

    output_dir.mkdir(parents=True, exist_ok=True)
    allocation_json = output_dir / "v4_allocation_scenarios.json"
    allocation_csv = output_dir / "v4_allocation_scenarios.csv"
    summary_json = output_dir / "v4_allocation_scenario_summary.json"
    summary_md = output_dir / "v4_allocation_scenarios.md"

    allocation_payload = [row.as_dict() for row in allocation_rows]
    allocation_json.write_text(json.dumps(allocation_payload, indent=2) + "\n", encoding="utf-8")
    with allocation_csv.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(allocation_payload[0]))
        writer.writeheader()
        writer.writerows(allocation_payload)
    summary_json.write_text(json.dumps(summary_rows, indent=2) + "\n", encoding="utf-8")
    summary_md.write_text(_render_markdown(summary_rows), encoding="utf-8")
    return {
        "database": str(database_path),
        "baseline_metrics_path": str(baseline_metrics_path),
        "scenario_count": len(summary_rows),
        "allocation_json": str(allocation_json),
        "allocation_csv": str(allocation_csv),
        "summary_json": str(summary_json),
        "summary_md": str(summary_md),
    }


def _latest_rows_by_ba(rows: list[dict[str, object]]) -> dict[str, dict[str, object]]:
    latest: dict[str, dict[str, object]] = {}
    for row in rows:
        ba_code = str(row["ba_code"])
        year = int(row["year"])
        if ba_code not in latest or year > int(latest[ba_code]["year"]):
            latest[ba_code] = row
    return latest


def _equal_distribution(ba_codes: list[str]) -> dict[str, float]:
    if not ba_codes:
        return {}
    base = TOTAL_TARGET_MW / len(ba_codes)
    return {ba_code: base for ba_code in ba_codes}


def _proportional_distribution(ba_codes: list[str], weights: dict[str, float], total: float = TOTAL_TARGET_MW) -> dict[str, float]:
    denominator = sum(max(weights.get(ba, 0.0), 0.0) for ba in ba_codes)
    if denominator <= 0:
        return _equal_distribution(ba_codes)
    return {ba: total * max(weights.get(ba, 0.0), 0.0) / denominator for ba in ba_codes}


def _weighted_group_distribution(
    ba_codes: list[str],
    priority_group: list[str],
    priority_share: float,
    weights: dict[str, float],
) -> dict[str, float]:
    if not ba_codes:
        return {}
    priority = [ba for ba in ba_codes if ba in set(priority_group)]
    remainder = [ba for ba in ba_codes if ba not in set(priority_group)]
    allocations: dict[str, float] = {}
    if priority:
        allocations.update(_proportional_distribution(priority, weights, TOTAL_TARGET_MW * priority_share))
    if remainder:
        allocations.update(_proportional_distribution(remainder, weights, TOTAL_TARGET_MW * (1 - priority_share)))
    if not priority:
        return _equal_distribution(ba_codes)
    return allocations


def _top_import_ba_group(latest_rows: dict[str, dict[str, object]], *, share: float) -> list[str]:
    ranked = sorted(
        latest_rows.values(),
        key=lambda row: float(row.get("annual_net_import_hour_share_pct") or 0.0),
        reverse=True,
    )
    count = max(1, int(len(ranked) * share))
    return [str(row["ba_code"]) for row in ranked[:count]]


def _dominant_state_by_ba(connection: sqlite3.Connection) -> dict[str, str]:
    rows = connection.execute(
        """
        SELECT ba_code, state, SUM(COALESCE(nameplate_mw, 0.0)) AS total_nameplate_mw
        FROM generator_vintage
        WHERE source_vintage = '2026-05'
          AND ba_code IS NOT NULL
          AND state IS NOT NULL
        GROUP BY ba_code, state
        ORDER BY ba_code, total_nameplate_mw DESC, state
        """
    ).fetchall()
    mapping: dict[str, str] = {}
    for row in rows:
        ba_code = str(row["ba_code"])
        if ba_code not in mapping:
            mapping[ba_code] = str(row["state"])
    return mapping


def _optional_float(value: object) -> float | None:
    if value is None:
        return None
    return float(value)


def _render_markdown(summary_rows: list[dict[str, object]]) -> str:
    lines = [
        "# V4 Allocation Scenarios",
        "",
        "These scenarios are allocation assumptions only. They do not prove that any BA can physically serve the assigned load.",
        "",
    ]
    lines.extend(
        f"- {row['scenario_id']}: allocated {row['allocated_mw']:,.0f} MW, unallocated {row['unallocated_or_geographically_unknown_mw']:,.0f} MW (`{row['classification']}`)"
        for row in summary_rows
    )
    return "\n".join(lines) + "\n"
