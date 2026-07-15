from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path

from grid_stress_test.storage.v4_sqlite import EIA930_REGION_CODES, EIA930_US_AGGREGATE_CODES
from grid_stress_test.workflows.v4 import _canonical_output_bytes


def test_published_ba_outputs_exclude_eia_aggregates() -> None:
    rows = json.loads(Path("reports/tables/v4_baseline_ba_metrics.json").read_text(encoding="utf-8"))
    codes = {row["ba_code"] for row in rows}
    assert not (codes & EIA930_REGION_CODES)
    assert not (codes & EIA930_US_AGGREGATE_CODES)


def test_published_allocations_reconcile_and_carry_required_assumptions() -> None:
    summary = json.loads(Path("reports/tables/v4_allocation_scenario_summary.json").read_text(encoding="utf-8"))
    assert len(summary) == 7
    for row in summary:
        assert abs(row["allocated_mw"] + row["unallocated_or_geographically_unknown_mw"] - 30_000.0) < 1e-6
        assert row["target_year"] == 2030
        assert 0 < row["peak_coincidence_factor"] <= 1


def test_future_retirements_are_not_silently_reported_as_zero() -> None:
    rows = json.loads(Path("reports/tables/v4_ba_year_exposure.json").read_text(encoding="utf-8"))
    assert rows
    assert all(row["planned_retirements_nameplate_mw_through_2030"] is None for row in rows)
    assert all(row["planned_nameplate_delta_mw"] is None for row in rows)
    assert all(row["planned_retirements_status"].startswith("not_assessable") for row in rows)


def test_published_markdown_has_portable_links_and_resolved_unknown_mw() -> None:
    paths = [Path("README.md"), *Path("docs").glob("v4-*.md")]
    combined = "\n".join(path.read_text(encoding="utf-8") for path in paths)
    assert "/E:/" not in combined
    assert "n/a MW" not in combined
    assert "30,000 MW as geographically unknown" in combined


def test_offline_build_manifest_matches_current_outputs() -> None:
    manifest = json.loads(Path("reports/tables/v4_offline_build_manifest.json").read_text(encoding="utf-8"))
    assert manifest["input_state"] == "complete"
    assert manifest["network_policy"] == "offline_after_snapshot_acquisition"
    for row in manifest["outputs"]:
        path = Path(row["path"])
        assert path.is_file()
        payload = _canonical_output_bytes(path)
        assert len(payload) == row["bytes"]
        assert sha256(payload).hexdigest() == row["sha256"]


def test_ci_is_api_key_free() -> None:
    workflow = Path(".github/workflows/tests.yml").read_text(encoding="utf-8")
    assert 'EIA_API_KEY: ""' in workflow
    assert "pytest" in workflow
