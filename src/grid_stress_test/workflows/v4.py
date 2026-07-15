"""Single-command offline rebuild for the V4 research package."""

from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path


def build_v4_offline(
    index_path: Path,
    *,
    database_path: Path = Path("data/processed/v4_openai_30gw.sqlite"),
    tables_dir: Path = Path("reports/tables"),
    figures_dir: Path = Path("reports/figures"),
    docs_dir: Path = Path("docs"),
    audit_id: str = "v4-quality-release",
) -> dict[str, object]:
    """Verify the frozen input and rebuild every V4 derived artifact offline."""

    from grid_stress_test.acquisition import verify_snapshot
    from grid_stress_test.evidence.v4 import run_v4_openai_evidence_ledger
    from grid_stress_test.exposure.v4 import run_v4_deterministic_exposure
    from grid_stress_test.metrics.v4 import run_v4_baseline_metrics
    from grid_stress_test.publish.v4 import build_v4_research_package
    from grid_stress_test.quality.v4 import run_v4_quality_control
    from grid_stress_test.robustness.v4 import run_v4_robustness_checks
    from grid_stress_test.scenarios.v4 import run_v4_allocation_scenarios
    from grid_stress_test.storage.v4_sqlite import normalize_v4_snapshot

    verified = verify_snapshot(index_path)
    normalization = normalize_v4_snapshot(index_path, database_path)
    quality = run_v4_quality_control(database_path, tables_dir, audit_id=audit_id)
    baseline = run_v4_baseline_metrics(
        database_path, tables_dir / "v4_ba_year_eligibility.json", tables_dir
    )
    evidence = run_v4_openai_evidence_ledger(database_path, tables_dir)
    allocation = run_v4_allocation_scenarios(
        database_path, tables_dir / "v4_baseline_ba_metrics.json", tables_dir
    )
    exposure = run_v4_deterministic_exposure(
        database_path,
        tables_dir / "v4_baseline_ba_metrics.json",
        tables_dir / "v4_allocation_scenarios.json",
        tables_dir,
    )
    robustness = run_v4_robustness_checks(
        database_path,
        tables_dir / "v4_baseline_ba_metrics.json",
        tables_dir / "v4_allocation_scenarios.json",
        tables_dir,
    )
    package = build_v4_research_package(
        tables_dir=tables_dir, figures_dir=figures_dir, docs_dir=docs_dir
    )

    manifest_path = write_v4_output_manifest(
        snapshot_id=verified["snapshot_id"],
        input_state=verified["state"],
        tables_dir=tables_dir,
        figures_dir=figures_dir,
        docs_dir=docs_dir,
    )
    return {
        "snapshot_id": verified["snapshot_id"],
        "normalization": normalization,
        "quality": quality["checks"],
        "baseline_rows": baseline["eligible_ba_year_rows"],
        "evidence": evidence,
        "allocation_scenarios": allocation["scenario_count"],
        "exposure_rows": exposure["exposure_rows"],
        "robustness_rows": robustness["rank_stability_rows"],
        "research_package": package,
        "build_manifest": manifest_path.as_posix(),
    }


def write_v4_output_manifest(
    *,
    snapshot_id: str,
    input_state: str = "complete",
    tables_dir: Path = Path("reports/tables"),
    figures_dir: Path = Path("reports/figures"),
    docs_dir: Path = Path("docs"),
) -> Path:
    """Write deterministic hashes for the current generated V4 package."""

    generated_docs = [
        docs_dir / "v4-methodology.md",
        docs_dir / "v4-data-dictionary.md",
        docs_dir / "v4-limitations.md",
        docs_dir / "v4-source-inventory.md",
        docs_dir / "v4-research-package.md",
    ]
    output_paths = sorted(
        [*tables_dir.glob("v4_*"), *figures_dir.glob("v4_*"), *generated_docs],
        key=lambda path: path.as_posix(),
    )
    manifest_path = tables_dir / "v4_offline_build_manifest.json"
    checksums = [
        {
            "path": path.as_posix(),
            "sha256": sha256(_canonical_output_bytes(path)).hexdigest(),
            "bytes": len(_canonical_output_bytes(path)),
            "hash_encoding": "canonical_lf_utf8" if path.suffix.lower() in _TEXT_OUTPUT_SUFFIXES else "raw_bytes",
        }
        for path in output_paths
        if path.is_file() and path != manifest_path
    ]
    manifest = {
        "snapshot_id": snapshot_id,
        "input_state": input_state,
        "network_policy": "offline_after_snapshot_acquisition",
        "output_count": len(checksums),
        "outputs": checksums,
    }
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest_path


_TEXT_OUTPUT_SUFFIXES = frozenset({".md", ".json", ".csv", ".svg"})


def _canonical_output_bytes(path: Path) -> bytes:
    raw = path.read_bytes()
    if path.suffix.lower() not in _TEXT_OUTPUT_SUFFIXES:
        return raw
    text = raw.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
    return text.encode("utf-8")
