import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REGISTRY_PATH = ROOT / "configs" / "v3_source_registry.json"
TARGETS_PATH = ROOT / "configs" / "v3_acquisition_targets.json"


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def test_v3_registry_and_targets_have_exact_complete_coverage() -> None:
    registry = _load(REGISTRY_PATH)
    target_config = _load(TARGETS_PATH)

    assert registry["registry_id"] == target_config["registry_id"]
    artifacts = registry["artifacts"]
    artifact_ids = [artifact["id"] for artifact in artifacts]
    assert len(artifact_ids) == len(set(artifact_ids))
    assert set(artifact_ids) == set(target_config["artifacts"])

    required_fields = {
        "id",
        "organization",
        "family",
        "requirement",
        "availability",
        "artifact_url",
        "source_page_url",
        "published_on",
        "format",
        "scope",
        "period",
        "units",
        "extract",
        "phases",
    }
    seen_targets: set[tuple[str, str]] = set()
    for artifact in artifacts:
        assert required_fields <= artifact.keys()
        assert artifact["availability"] == "published"
        assert artifact["requirement"] in {"required", "context"}
        assert artifact["artifact_url"].startswith("https://")
        assert artifact["source_page_url"].startswith("https://")
        assert artifact["published_on"] or artifact.get("publication_date_status")
        assert artifact["units"]
        assert artifact["extract"]

        targets = target_config["artifacts"][artifact["id"]]["targets"]
        assert targets
        assert targets[0]["url"] == artifact["artifact_url"]
        for target in targets:
            assert target["url"].startswith("https://")
            assert target["format"] == artifact["format"]
            key = (artifact["id"], target["member_id"])
            assert key not in seen_targets
            seen_targets.add(key)


def test_v3_registry_has_required_iso_ne_vintages_and_no_old_boundary_inputs() -> None:
    registry = _load(REGISTRY_PATH)
    artifacts = {artifact["id"]: artifact for artifact in registry["artifacts"]}

    for year in range(2023, 2027):
        assert f"iso_ne_celt_{year}" in artifacts
        assert f"iso_ne_forecast_data_{year}" in artifacts

    serialized = json.dumps(registry).lower()
    assert "pjm.com" not in serialized
    assert "ercot.com" not in serialized
    assert artifacts["eia930_isne_hourly_2020_2025"]["facets"]["respondent"] == "ISNE"


def test_v3_icr_and_fca_sources_cover_common_auction_periods() -> None:
    artifacts = {
        artifact["id"]: artifact for artifact in _load(REGISTRY_PATH)["artifacts"]
    }
    icr = set(artifacts["iso_ne_historical_icr_values"]["coverage_keys"])
    obligations = set(artifacts["iso_ne_fca_obligations"]["coverage_keys"])

    assert icr & obligations >= {"FCA14", "FCA15", "FCA16", "FCA17", "FCA18"}


def test_v3_model_input_map_references_only_registered_artifacts() -> None:
    registry = _load(REGISTRY_PATH)
    artifact_ids = {artifact["id"] for artifact in registry["artifacts"]}

    for mapped_ids in registry["model_input_map"].values():
        assert mapped_ids
        assert set(mapped_ids) <= artifact_ids


def test_v3_eia_target_is_explicitly_iso_ne() -> None:
    targets = _load(TARGETS_PATH)["artifacts"]["eia930_isne_hourly_2020_2025"][
        "targets"
    ]

    assert targets == [
        {
            "member_id": "isne_hourly_2020_2025",
            "url": "https://api.eia.gov/v2/electricity/rto/region-data/data/",
            "format": "json_api",
            "mode": "eia930_api",
            "respondent": "ISNE",
            "start": "2020-01-01T00",
            "end": "2025-12-31T23",
            "data_types": ["D", "DF", "NG", "TI"],
            "page_length": 5000,
        }
    ]
