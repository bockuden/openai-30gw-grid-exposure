"""V4 entry points for the single automatic, immutable acquisition workflow."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .acquisition import acquire_snapshot, verify_snapshot
from .contracts.v4 import validate_v4_contract_files


V4_REGISTRY_PATH = Path("configs/v4_source_registry.json")
V4_TARGETS_PATH = Path("configs/v4_acquisition_targets.json")
V4_OUTPUT_ROOT = Path("data/raw/snapshots")
V4_CACHE_ROOT = Path("data/cache/v4_acquisition")


def acquire_v4_snapshot(snapshot_id: str, *, output_root: Path = V4_OUTPUT_ROOT, cache_root: Path = V4_CACHE_ROOT) -> dict[str, Any]:
    """Acquire every required V4 source; exceptions stay explicitly excluded."""
    validate_v4_contract_files()
    return acquire_snapshot(
        snapshot_id,
        registry_path=V4_REGISTRY_PATH,
        targets_path=V4_TARGETS_PATH,
        output_root=output_root,
        cache_root=cache_root,
    )


def verify_v4_snapshot(index_path: Path) -> dict[str, Any]:
    """Verify V4 snapshot hashes and its required-versus-excluded boundary offline."""
    return verify_snapshot(index_path)
