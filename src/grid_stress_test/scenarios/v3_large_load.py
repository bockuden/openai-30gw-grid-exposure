"""Phase 7 large-load assumptions and sensitivity paths for V3 ISO-NE."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import csv
import json
from pathlib import Path
import sqlite3


LARGE_LOAD_SCHEMA = """
CREATE TABLE IF NOT EXISTS large_load_assumption (
 source_manifest_id TEXT NOT NULL REFERENCES source_manifest(source_manifest_id),
 scenario_id TEXT NOT NULL,
 region_id TEXT NOT NULL,
 target_year INTEGER NOT NULL,
 load_class TEXT NOT NULL,
 incremental_peak_mw REAL NOT NULL,
 classification TEXT NOT NULL CHECK(classification IN ('official','derived','sensitivity_only')),
 timing_rule TEXT NOT NULL,
 realization_rule TEXT NOT NULL,
 double_counting_rule TEXT NOT NULL,
 source_locator TEXT NOT NULL,
 notes TEXT NOT NULL,
 PRIMARY KEY(source_manifest_id, scenario_id, region_id, target_year, load_class)
);
"""

MANIFEST_ID = "v3-2026-07-13:iso_ne_large_loads_2026:report:1e6957c4d60d"
REGION_ID = "ISO_NE_SYSTEM"
LOAD_CLASS = "large_load"
SOURCE_LOCATOR = "slides 14-16 of Final Draft 2026 Large Load Forecast"
TIMING_RULE = (
    "Projects not under construction are excluded from winter 2026/2027 and from summer 2026 and 2027; "
    "later annual timing is not explicitly published in MW terms."
)
REALIZATION_RULE = (
    "Included projects must exceed 20 MW, enter a formal study agreement, and are translated through ISO-NE "
    "derating and hourly-profile steps before entering the CELT waterfall."
)
DOUBLE_COUNTING_RULE = (
    "Use the ISO-NE CELT large-load waterfall only; do not add separate public announcements or national data-center "
    "energy figures on top of this source."
)


@dataclass(frozen=True, slots=True)
class LargeLoadRow:
    source_manifest_id: str
    scenario_id: str
    region_id: str
    target_year: int
    load_class: str
    incremental_peak_mw: float
    classification: str
    timing_rule: str
    realization_rule: str
    double_counting_rule: str
    source_locator: str
    notes: str


def run_phase7_large_loads(database_path: Path, output_dir: Path) -> dict:
    """Populate Phase 7 large-load assumptions and write scenario artifacts."""

    connection = sqlite3.connect(database_path)
    connection.row_factory = sqlite3.Row
    connection.executescript(LARGE_LOAD_SCHEMA)
    _require_manifest(connection, MANIFEST_ID)
    rows = _build_large_load_rows()
    connection.execute("DELETE FROM large_load_assumption WHERE source_manifest_id = ?", (MANIFEST_ID,))
    connection.executemany(
        "INSERT INTO large_load_assumption VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        [tuple(asdict(row).values()) for row in rows],
    )
    output_paths = _write_outputs(output_dir, rows)
    connection.commit()
    connection.close()
    return {
        "row_count": len(rows),
        "official_rows": sum(row.classification == "official" for row in rows),
        "derived_rows": sum(row.classification == "derived" for row in rows),
        "sensitivity_only_rows": sum(row.classification == "sensitivity_only" for row in rows),
        "outputs": {key: str(value) for key, value in output_paths.items()},
    }


def _build_large_load_rows() -> list[LargeLoadRow]:
    rows: list[LargeLoadRow] = []

    official_notes = (
        "ISO-NE states that no listed project is under construction, so immediate upcoming winter 2026/2027 and "
        "summer 2026 and 2027 large-load impacts are zero."
    )
    for year in (2026, 2027):
        rows.append(
            LargeLoadRow(
                source_manifest_id=MANIFEST_ID,
                scenario_id="iso_ne_celt2026_large_load_official_near_term_zero",
                region_id=REGION_ID,
                target_year=year,
                load_class=LOAD_CLASS,
                incremental_peak_mw=0.0,
                classification="official",
                timing_rule=TIMING_RULE,
                realization_rule=REALIZATION_RULE,
                double_counting_rule=DOUBLE_COUNTING_RULE,
                source_locator=SOURCE_LOCATOR,
                notes=official_notes,
            )
        )

    # Source-backed derivation from slide 14 plus slide 9:
    # - included projects are 200 MW data center and 85 MW general electrification
    # - immediate periods stay zero because no project is under construction
    # - from 2028 onward, base applies one entered-study milestone factor (60%)
    #   and the explicit 70% data-center utilization derate
    base_value = round(200.0 * 0.60 * 0.70 + 85.0 * 0.60, 3)
    low_value = round(200.0 * 0.40 * 0.70 + 85.0 * 0.40, 3)
    high_value = round(200.0 * 0.80 * 0.70 + 85.0 * 0.80, 3)
    assumptions_note = (
        "Derived from the reported included-project nameplate inventory (200 MW data center, 85 MW general electrification), "
        "the medium-uncertainty 40-80% effective-nameplate range, and the explicit 70% data-center utilization factor."
    )
    for year in (2026, 2027):
        for scenario_id, classification, value, note in (
            ("iso_ne_celt2026_large_load_base", "derived", 0.0, assumptions_note),
            ("iso_ne_celt2026_large_load_low", "sensitivity_only", 0.0, assumptions_note),
            ("iso_ne_celt2026_large_load_high", "sensitivity_only", 0.0, assumptions_note),
        ):
            rows.append(
                LargeLoadRow(
                    source_manifest_id=MANIFEST_ID,
                    scenario_id=scenario_id,
                    region_id=REGION_ID,
                    target_year=year,
                    load_class=LOAD_CLASS,
                    incremental_peak_mw=value,
                    classification=classification,
                    timing_rule=TIMING_RULE,
                    realization_rule=REALIZATION_RULE,
                    double_counting_rule=DOUBLE_COUNTING_RULE,
                    source_locator=SOURCE_LOCATOR,
                    notes="Near-term zero inherited from the official exclusion of non-construction projects. " + note,
                )
            )
    for year in (2028, 2029, 2030):
        rows.extend(
            (
                LargeLoadRow(
                    source_manifest_id=MANIFEST_ID,
                    scenario_id="iso_ne_celt2026_large_load_base",
                    region_id=REGION_ID,
                    target_year=year,
                    load_class=LOAD_CLASS,
                    incremental_peak_mw=base_value,
                    classification="derived",
                    timing_rule="Step from zero near-term periods to a constant post-2027 screening increment because the source does not publish annual MW timing beyond the near-term exclusion rule.",
                    realization_rule=REALIZATION_RULE,
                    double_counting_rule=DOUBLE_COUNTING_RULE,
                    source_locator=SOURCE_LOCATOR,
                    notes=assumptions_note,
                ),
                LargeLoadRow(
                    source_manifest_id=MANIFEST_ID,
                    scenario_id="iso_ne_celt2026_large_load_low",
                    region_id=REGION_ID,
                    target_year=year,
                    load_class=LOAD_CLASS,
                    incremental_peak_mw=low_value,
                    classification="sensitivity_only",
                    timing_rule="Same timing as the base path; only the effective-nameplate fraction changes.",
                    realization_rule=REALIZATION_RULE,
                    double_counting_rule=DOUBLE_COUNTING_RULE,
                    source_locator=SOURCE_LOCATOR,
                    notes="Lower bound of the medium-uncertainty 40-80% effective-nameplate range combined with the explicit 70% data-center utilization factor.",
                ),
                LargeLoadRow(
                    source_manifest_id=MANIFEST_ID,
                    scenario_id="iso_ne_celt2026_large_load_high",
                    region_id=REGION_ID,
                    target_year=year,
                    load_class=LOAD_CLASS,
                    incremental_peak_mw=high_value,
                    classification="sensitivity_only",
                    timing_rule="Same timing as the base path; only the effective-nameplate fraction changes.",
                    realization_rule=REALIZATION_RULE,
                    double_counting_rule=DOUBLE_COUNTING_RULE,
                    source_locator=SOURCE_LOCATOR,
                    notes="Upper bound of the medium-uncertainty 40-80% effective-nameplate range combined with the explicit 70% data-center utilization factor.",
                ),
            )
        )
    return rows


def _write_outputs(output_dir: Path, rows: list[LargeLoadRow]) -> dict[str, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = output_dir / "v3_large_load_scenarios.csv"
    json_path = output_dir / "v3_large_load_scenarios.json"
    md_path = output_dir / "v3_large_load_scenarios.md"

    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(asdict(rows[0]).keys()))
        writer.writeheader()
        writer.writerows(asdict(row) for row in rows)
    json_path.write_text(json.dumps([asdict(row) for row in rows], indent=2) + "\n", encoding="utf-8")
    md_path.write_text(_render_markdown(rows), encoding="utf-8")
    return {"csv": csv_path, "json": json_path, "md": md_path}


def _render_markdown(rows: list[LargeLoadRow]) -> str:
    grouped: dict[str, dict[int, float]] = {}
    class_by_scenario: dict[str, str] = {}
    notes_by_scenario: dict[str, str] = {}
    for row in rows:
        grouped.setdefault(row.scenario_id, {})[row.target_year] = row.incremental_peak_mw
        class_by_scenario[row.scenario_id] = row.classification
        notes_by_scenario[row.scenario_id] = row.notes
    lines = [
        "# V3 Large-Load Sensitivities",
        "",
        "## Decision",
        "",
        "Phase 7 is accepted with one official near-term zero path and later screening paths that are either explicitly derived from the ISO-NE presentation or clearly labeled sensitivity-only.",
        "",
        "## Scenarios",
        "",
        "| Scenario | Class | 2026 | 2027 | 2028 | 2029 | 2030 |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for scenario_id in sorted(grouped):
        values = grouped[scenario_id]
        def show(year: int) -> str:
            return "n/a" if year not in values else f"{values[year]:,.1f}"
        lines.append(
            f"| {scenario_id} | {class_by_scenario[scenario_id]} | "
            f"{show(2026)} | {show(2027)} | {show(2028)} | {show(2029)} | {show(2030)} |"
        )
    lines.extend(
        [
            "",
            "## Source-backed assumptions",
            "",
            "- Included projects in the presentation are one 200 MW data center in NEMA through 2027 and one 85 MW general-electrification project through 2040.",
            "- Immediate upcoming winter 2026/2027 and summer 2026 and 2027 impacts are zero because no listed project is under construction.",
            "- Data centers use an explicit 70% utilization derate in the ISO-NE presentation.",
            "- Medium-uncertainty projects typically map to 40-80% of reported nameplate after derating.",
            "",
            "## Notes",
            "",
        ]
    )
    for scenario_id in sorted(notes_by_scenario):
        lines.append(f"- `{scenario_id}`: {notes_by_scenario[scenario_id]}")
    lines.append("")
    return "\n".join(lines)


def _require_manifest(connection: sqlite3.Connection, source_manifest_id: str) -> None:
    row = connection.execute(
        "SELECT 1 FROM source_manifest WHERE source_manifest_id = ?",
        (source_manifest_id,),
    ).fetchone()
    if row is None:
        raise ValueError(f"missing source manifest {source_manifest_id!r}")
