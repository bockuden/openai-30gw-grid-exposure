"""Phase 10 research package and visual outputs for V4."""

from __future__ import annotations

import json
from pathlib import Path


def build_v4_research_package(
    *,
    tables_dir: Path = Path("reports/tables"),
    figures_dir: Path = Path("reports/figures"),
    docs_dir: Path = Path("docs"),
) -> dict[str, object]:
    """Build V4 Phase 10 documents and SVG figures offline."""

    figures_dir.mkdir(parents=True, exist_ok=True)
    docs_dir.mkdir(parents=True, exist_ok=True)

    allocation_summary = _load_json(tables_dir / "v4_allocation_scenario_summary.json")
    exposure_summary = _load_json(tables_dir / "v4_exposure_summary.json")
    exposure_rows = _load_json(tables_dir / "v4_ba_year_exposure.json")
    waterfall_rows = _load_json(tables_dir / "v4_exposure_waterfall.json")
    robustness_summary = _load_json(tables_dir / "v4_robustness_summary.json")
    realization_rows = _load_json(tables_dir / "v4_realization_outcomes.json")
    evidence_ledger = _load_json(tables_dir / "v4_openai_evidence_ledger.json")
    quality_control = _load_json(tables_dir / "v4_quality_control.json")

    waterfall_svg = figures_dir / "v4_allocated_unallocated_waterfall.svg"
    heatmap_svg = figures_dir / "v4_scenario_heatmap.svg"
    planned_svg = figures_dir / "v4_planned_vs_ai_load.svg"
    robustness_svg = figures_dir / "v4_rank_stability.svg"
    top_ba_svg = figures_dir / "v4_top_ba_exposure.svg"

    waterfall_svg.write_text(_allocated_unallocated_waterfall_svg(allocation_summary), encoding="utf-8")
    heatmap_svg.write_text(_scenario_heatmap_svg(exposure_summary), encoding="utf-8")
    planned_svg.write_text(_planned_vs_ai_svg(waterfall_rows), encoding="utf-8")
    robustness_svg.write_text(_robustness_svg(robustness_summary), encoding="utf-8")
    top_ba_svg.write_text(_top_ba_svg(exposure_rows), encoding="utf-8")

    methodology = docs_dir / "v4-methodology.md"
    dictionary = docs_dir / "v4-data-dictionary.md"
    limitations = docs_dir / "v4-limitations.md"
    inventory = docs_dir / "v4-source-inventory.md"
    package_report = docs_dir / "v4-research-package.md"

    methodology.write_text(_methodology_md(quality_control, evidence_ledger), encoding="utf-8")
    dictionary.write_text(_dictionary_md(), encoding="utf-8")
    limitations.write_text(_limitations_md(evidence_ledger, robustness_summary), encoding="utf-8")
    inventory.write_text(_inventory_md(), encoding="utf-8")
    package_report.write_text(
        _package_md(
            allocation_summary,
            exposure_summary,
            robustness_summary,
            [
                waterfall_svg,
                heatmap_svg,
                planned_svg,
                robustness_svg,
                top_ba_svg,
            ],
        ),
        encoding="utf-8",
    )

    manifest = {
        "docs": [
            methodology.as_posix(),
            dictionary.as_posix(),
            limitations.as_posix(),
            inventory.as_posix(),
            package_report.as_posix(),
        ],
        "figures": [
            waterfall_svg.as_posix(),
            heatmap_svg.as_posix(),
            planned_svg.as_posix(),
            robustness_svg.as_posix(),
            top_ba_svg.as_posix(),
        ],
        "geometry_map_status": "not_published_no_accepted_ba_geometry_source_in_v4_automatic_core",
    }
    manifest_path = tables_dir / "v4_research_package_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return {
        "manifest_json": str(manifest_path),
        "doc_count": len(manifest["docs"]),
        "figure_count": len(manifest["figures"]),
        "geometry_map_status": manifest["geometry_map_status"],
    }


def _load_json(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def _allocated_unallocated_waterfall_svg(rows: list[dict[str, object]]) -> str:
    width = 960
    height = 420
    chart_y = 320
    bar_width = 90
    spacing = 45
    max_mw = max(float(row["total_target_mw"]) for row in rows) if rows else 30000.0
    parts = [_svg_header(width, height, "V4 allocated vs unallocated 30-GW waterfall")]
    parts.append('<text x="40" y="30" font-size="20" font-family="Arial">V4 allocated vs unallocated 30-GW waterfall</text>')
    parts.append('<text x="40" y="52" font-size="12" font-family="Arial">Metric: scenario allocated MW and explicit geographically unknown residual. Limitation: not a transmission or adequacy result.</text>')
    for i, row in enumerate(rows):
        x = 60 + i * (bar_width + spacing)
        allocated = float(row["allocated_mw"])
        unknown = float(row["unallocated_or_geographically_unknown_mw"])
        alloc_h = allocated / max_mw * 220
        unk_h = unknown / max_mw * 220
        parts.append(f'<rect x="{x}" y="{chart_y-alloc_h}" width="{bar_width}" height="{alloc_h}" fill="#1f77b4"/>')
        parts.append(f'<rect x="{x}" y="{chart_y-alloc_h-unk_h}" width="{bar_width}" height="{unk_h}" fill="#ff7f0e"/>')
        parts.append(f'<text x="{x+bar_width/2}" y="{chart_y+18}" text-anchor="middle" font-size="10" font-family="Arial">{row["scenario_id"]}</text>')
        parts.append(f'<text x="{x+bar_width/2}" y="{chart_y-alloc_h-unk_h-6}" text-anchor="middle" font-size="10" font-family="Arial">{int(allocated+unknown):,}</text>')
    parts.append('<rect x="720" y="90" width="14" height="14" fill="#1f77b4"/><text x="742" y="102" font-size="11" font-family="Arial">Allocated MW</text>')
    parts.append('<rect x="720" y="115" width="14" height="14" fill="#ff7f0e"/><text x="742" y="127" font-size="11" font-family="Arial">Unallocated / geographically unknown MW</text>')
    parts.append(_svg_footer())
    return "".join(parts)


def _scenario_heatmap_svg(rows: list[dict[str, object]]) -> str:
    allocated = [row for row in rows if int(row["ba_count"]) > 0]
    width = 900
    height = 320
    cell_w = 180
    cell_h = 70
    x0 = 180
    y0 = 70
    parts = [_svg_header(width, height, "V4 scenario heatmap")]
    parts.append('<text x="40" y="30" font-size="20" font-family="Arial">V4 scenario heatmap</text>')
    parts.append('<text x="40" y="52" font-size="12" font-family="Arial">Metric: average peak-growth and average import-dependence exposure by scenario. Limitation: descriptive BA-level summary only.</text>')
    cols = [("average_peak_growth_pct", "Avg peak growth %"), ("average_import_dependency_pct", "Avg import dep. %")]
    for c, (_, title) in enumerate(cols):
        parts.append(f'<text x="{x0 + c*cell_w + cell_w/2}" y="{y0-18}" text-anchor="middle" font-size="12" font-family="Arial">{title}</text>')
    max_vals = {
        "average_peak_growth_pct": max(float(row["average_peak_growth_pct"] or 0.0) for row in allocated) if allocated else 1.0,
        "average_import_dependency_pct": max(float(row["average_import_dependency_pct"] or 0.0) for row in allocated) if allocated else 1.0,
    }
    for r, row in enumerate(allocated):
        y = y0 + r * cell_h
        parts.append(f'<text x="170" y="{y+28}" text-anchor="end" font-size="11" font-family="Arial">{row["scenario_id"]}</text>')
        for c, (key, _) in enumerate(cols):
            value = float(row[key] or 0.0)
            color = _heat_color(value / max_vals[key] if max_vals[key] else 0.0)
            x = x0 + c * cell_w
            parts.append(f'<rect x="{x}" y="{y}" width="{cell_w-10}" height="50" fill="{color}" stroke="#ffffff"/>')
            parts.append(f'<text x="{x+(cell_w-10)/2}" y="{y+30}" text-anchor="middle" font-size="12" font-family="Arial">{value:.2f}</text>')
    parts.append(_svg_footer())
    return "".join(parts)


def _planned_vs_ai_svg(rows: list[dict[str, object]]) -> str:
    scenario = "balanced_candidate_ba"
    filtered = sorted(
        [row for row in rows if row["scenario_id"] == scenario],
        key=lambda row: float(row["ai_incremental_peak_mw"]),
        reverse=True,
    )[:10]
    width = 980
    height = 420
    parts = [_svg_header(width, height, "V4 planned additions/retirements versus AI load")]
    parts.append('<text x="40" y="30" font-size="20" font-family="Arial">V4 planned additions/retirements versus AI load (top 10 BAs, balanced scenario)</text>')
    parts.append('<text x="40" y="52" font-size="12" font-family="Arial">Metric: AI incremental peak MW versus reported 2030 planned nameplate delta. Limitation: nameplate is not firm capacity.</text>')
    max_val = max(
        max(float(r["ai_incremental_peak_mw"]), _planned_additions_value(r))
        for r in filtered
    ) if filtered else 1.0
    for i, row in enumerate(filtered):
        y = 85 + i * 30
        ai_w = float(row["ai_incremental_peak_mw"]) / max_val * 300
        planned = _planned_additions_value(row)
        delta_w = planned / max_val * 300
        parts.append(f'<text x="90" y="{y+12}" text-anchor="end" font-size="11" font-family="Arial">{row["ba_code"]}</text>')
        parts.append(f'<rect x="110" y="{y}" width="{ai_w}" height="12" fill="#1f77b4"/>')
        parts.append(f'<rect x="450" y="{y}" width="{delta_w}" height="12" fill="#2ca02c"/>')
        parts.append(f'<text x="{115+ai_w}" y="{y+10}" font-size="10" font-family="Arial">{float(row["ai_incremental_peak_mw"]):.0f}</text>')
        parts.append(f'<text x="{455+delta_w}" y="{y+10}" font-size="10" font-family="Arial">{planned:.0f}</text>')
    parts.append('<text x="110" y="385" font-size="11" font-family="Arial">Blue: AI incremental peak MW</text>')
    parts.append('<text x="450" y="385" font-size="11" font-family="Arial">Green: proposed additions through 2030; future retirements are not assessable</text>')
    parts.append(_svg_footer())
    return "".join(parts)


def _planned_additions_value(row: dict[str, object]) -> float:
    if "planned_additions_nameplate_mw_through_2030" in row:
        return float(row["planned_additions_nameplate_mw_through_2030"] or 0.0)
    return max(float(row.get("planned_nameplate_delta_mw") or 0.0), 0.0)


def _robustness_svg(summary: dict[str, object]) -> str:
    width = 760
    height = 300
    parts = [_svg_header(width, height, "V4 robustness summary")]
    parts.append('<text x="40" y="30" font-size="20" font-family="Arial">V4 rank stability and realization summary</text>')
    parts.append('<text x="40" y="52" font-size="12" font-family="Arial">Metric: top-10 overlap and proposed-cohort realization. Limitation: retrospective cohort matching is by generator id across vintages.</text>')
    weather = float(summary["weather_rank_stability"]["average_top10_overlap_rate"] or 0.0) * 100.0
    missing = float(summary["missing_data_sensitivity"]["average_top10_overlap_rate"] or 0.0) * 100.0
    completion = float(summary["realization_outcomes"]["completion_rate_pct"] or 0.0)
    cancel = float(summary["realization_outcomes"]["cancellation_rate_pct"] or 0.0)
    metrics = [("Weather top-10 overlap", weather, "#1f77b4"), ("Missing-data top-10 overlap", missing, "#ff7f0e"), ("Completion rate", completion, "#2ca02c"), ("Cancellation rate", cancel, "#d62728")]
    max_val = 100.0
    for i, (label, value, color) in enumerate(metrics):
        x = 60 + i * 160
        h = value / max_val * 150
        parts.append(f'<rect x="{x}" y="{230-h}" width="80" height="{h}" fill="{color}"/>')
        parts.append(f'<text x="{x+40}" y="{245}" text-anchor="middle" font-size="10" font-family="Arial">{label}</text>')
        parts.append(f'<text x="{x+40}" y="{224-h}" text-anchor="middle" font-size="11" font-family="Arial">{value:.2f}%</text>')
    parts.append(_svg_footer())
    return "".join(parts)


def _top_ba_svg(rows: list[dict[str, object]]) -> str:
    filtered = sorted(
        [row for row in rows if row["scenario_id"] == "balanced_candidate_ba"],
        key=lambda row: (float(row["peak_growth_pct"] or 0.0), float(row["historical_import_dependency_pct"] or 0.0)),
        reverse=True,
    )[:12]
    width = 960
    height = 420
    parts = [_svg_header(width, height, "V4 top BA exposure rows")]
    parts.append('<text x="40" y="30" font-size="20" font-family="Arial">Top BA exposure rows (balanced scenario)</text>')
    parts.append('<text x="40" y="52" font-size="12" font-family="Arial">Metric: peak-growth exposure ranked with import dependence as tie-breaker. Limitation: not a geographic map because no accepted BA geometry source is in the automatic V4 core.</text>')
    max_growth = max(float(row["peak_growth_pct"] or 0.0) for row in filtered) if filtered else 1.0
    for i, row in enumerate(filtered):
        y = 85 + i * 25
        w = float(row["peak_growth_pct"] or 0.0) / max_growth * 340
        color = {"high": "#d62728", "elevated": "#ff7f0e", "moderate": "#bcbd22", "low": "#2ca02c"}.get(str(row["exposure_level"]), "#999999")
        parts.append(f'<text x="90" y="{y+10}" text-anchor="end" font-size="11" font-family="Arial">{row["ba_code"]}</text>')
        parts.append(f'<rect x="110" y="{y}" width="{w}" height="12" fill="{color}"/>')
        parts.append(f'<text x="{118+w}" y="{y+10}" font-size="10" font-family="Arial">{float(row["peak_growth_pct"] or 0.0):.2f}% / {float(row["historical_import_dependency_pct"] or 0.0):.2f}%</text>')
    parts.append(_svg_footer())
    return "".join(parts)


def _methodology_md(quality_control: dict[str, object], evidence_ledger: dict[str, object]) -> str:
    checks = quality_control.get("checks", {})
    site_audit = evidence_ledger.get("site_mapping_audit", {})
    return "\n".join(
        [
            "# V4 Methodology",
            "",
            "V4 is a balancing-authority-level allocation-sensitivity and exposure screen for transparent hypothetical allocations of OpenAI's publicly reported 30-GW compute ambition by 2030.",
            "",
            "## Method summary",
            "",
            "1. Acquire reproducible automatic artifacts into an immutable snapshot.",
            "2. Normalize hourly BA balance observations, generator vintages, and OpenAI target evidence into a dedicated SQLite database.",
            "3. Audit BA-year quality and retain explicit `accepted_for_historical_screening`, `accepted_with_exclusions`, and `not_assessable` boundaries.",
            "4. Build descriptive historical baseline metrics.",
            "5. Preserve the OpenAI evidence ledger and the explicit geographically unknown residual.",
            "6. Create reconciliation-safe allocation scenarios totaling 30,000 MW including the residual bucket.",
            "7. Convert the latest eligible baseline BA rows into descriptive 2030 scenario exposure rows.",
            "8. Run robustness checks for weather-year stability, missing-data sensitivity, and project realization across vintages.",
            "",
            "## Current audited scope",
            "",
            f"- BA-year rows audited: {checks.get('ba_year_rows', 'n/a')}",
            f"- Accepted for historical screening: {checks.get('status_counts', {}).get('accepted_for_historical_screening', 'n/a')}",
            f"- Accepted with exclusions: {checks.get('status_counts', {}).get('accepted_with_exclusions', 'n/a')}",
            f"- Not assessable: {checks.get('status_counts', {}).get('not_assessable', 'n/a')}",
            f"- 2030 geographically unknown MW in automatic core: {float(site_audit.get('unallocated_or_geographically_unknown_mw_2030', 0.0)):,.0f}",
            "",
            "## Claim boundary",
            "",
            "V4 does not publish resource adequacy, blackout probability, transfer capability, or a physical statement that a BA can import a stated number of MW.",
        ]
    ) + "\n"


def _dictionary_md() -> str:
    return "\n".join(
        [
            "# V4 Data Dictionary",
            "",
            "| Field | Meaning |",
            "|---|---|",
            "| `annual_peak_demand_mw` | Observed historical annual peak BA demand in MW |",
            "| `peak_hour_net_generation_to_demand_ratio` | Ratio of observed net generation to demand in the annual peak hour |",
            "| `peak_period_net_import_share_pct` | Share of annual-peak demand supplied by net imports in the annual peak hour, when positive |",
            "| `allocation_mw` | Scenario-assigned AI incremental peak MW for a BA |",
            "| `scenario_peak_mw` | Baseline peak plus AI incremental peak MW |",
            "| `planned_additions_nameplate_mw_through_2030` | Cumulative current-vintage proposed nameplate with reported operating dates after the source cutoff and through 2030 |",
            "| `planned_retirements_nameplate_mw_through_2030` | Future retirements through 2030 when published by the accepted source; otherwise null/not assessable |",
            "| `exposure_level` | Declared descriptive label derived from peak-growth and import-dependence thresholds |",
            "| `accepted_with_exclusions` | BA-year passed into descriptive screening but carries machine-readable exclusions |",
            "| `unallocated_or_geographically_unknown_mw` | Portion of the 30-GW target not supported by automatic geographic evidence |",
        ]
    ) + "\n"


def _limitations_md(evidence_ledger: dict[str, object], robustness_summary: dict[str, object]) -> str:
    site_audit = evidence_ledger.get("site_mapping_audit", {})
    return "\n".join(
        [
            "# V4 Limitations",
            "",
            "1. V4 is a BA-level descriptive screen, not a transmission or adequacy model.",
            "2. The automatic core currently preserves the full named-site component as geographically unknown until a stable official named-site artifact can be acquired reproducibly.",
            "3. Reported generator nameplate is not firm capacity and is never added to observed generation to claim surplus.",
            "4. Historical interchange is evidence of observed dependence, not available future transfer capability.",
            "5. No accepted BA geometry source exists in the automatic V4 core, so the research package does not publish a geographic BA map.",
            f"6. Missing-data sensitivity is material: average top-10 overlap drops to {float(robustness_summary['missing_data_sensitivity']['average_top10_overlap_rate'] or 0.0)*100.0:.2f}% when BA-years with exclusions are removed from the comparison set.",
            f"7. The automatic core currently retains {float(site_audit.get('unallocated_or_geographically_unknown_mw_2030', 0.0)):,.0f} MW as geographically unknown in 2030.",
            "8. EIA-860M provides proposed additions, but the accepted current-vintage extract does not provide source-backed future retirements through 2030; those values remain not assessable.",
        ]
    ) + "\n"


def _inventory_md() -> str:
    return "\n".join(
        [
            "# V4 Source Inventory",
            "",
            "- EIA-930 API monthly hourly members for 2019-2025; EIA regional and US48 aggregates are classified and excluded from BA arithmetic",
            "- EIA-860M generator inventories for 2024-05 and 2026-05",
            "- Preserved OpenAI official-account platform capture for the 10-GW and 30-GW statements",
            "- Manual named-site artifact remains outside automatic arithmetic until a stable downloadable official source is available",
            "",
            "See also [v4-source-access.md](v4-source-access.md) and [execution-plan-v4.en.md](execution-plan-v4.en.md).",
        ]
    ) + "\n"


def _package_md(
    allocation_summary: list[dict[str, object]],
    exposure_summary: list[dict[str, object]],
    robustness_summary: dict[str, object],
    figure_paths: list[Path],
) -> str:
    return "\n".join(
        [
            "# V4 Research Package",
            "",
            "This document lists the publishable V4 package generated from the frozen automatic core.",
            "",
            "## Included figures",
            "",
            *[f"- [{path.name}](../reports/figures/{path.name})" for path in figure_paths],
            "",
            "## Key package notes",
            "",
            f"- Allocation scenarios in summary: {len(allocation_summary)}",
            f"- Exposure scenarios in summary: {len(exposure_summary)}",
            f"- Robustness weather-year average top-10 overlap: {float(robustness_summary['weather_rank_stability']['average_top10_overlap_rate'] or 0.0)*100.0:.2f}%",
            f"- Geometry map status: not published because no accepted BA geometry source exists in the V4 automatic core",
        ]
    ) + "\n"


def _svg_header(width: int, height: int, title: str) -> str:
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="{title}"><rect width="100%" height="100%" fill="white"/>'


def _svg_footer() -> str:
    return "</svg>"


def _heat_color(ratio: float) -> str:
    ratio = max(0.0, min(1.0, ratio))
    r = int(255 * ratio)
    g = int(230 - 120 * ratio)
    b = int(255 - 180 * ratio)
    return f"rgb({r},{g},{b})"
