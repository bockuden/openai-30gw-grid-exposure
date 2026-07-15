from __future__ import annotations

from copy import deepcopy
import json
import os
from pathlib import Path
import shutil
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

from grid_stress_test.acquisition import _default_transport, _download_eia930, acquire_snapshot
from grid_stress_test.cli import main as cli_main
from grid_stress_test.contracts.v3 import (
    V3ContractError,
    validate_v3_contract_files,
    validate_v3_registry_and_targets,
    validate_v3_snapshot_index,
)


ROOT = Path(__file__).resolve().parents[1]


def _load(name: str) -> dict:
    return json.loads((ROOT / "configs" / name).read_text(encoding="utf-8"))


def _valid_snapshot_index() -> dict:
    registry = _load("v3_source_registry.json")
    targets = _load("v3_acquisition_targets.json")
    snapshot_id = "v3-2026-07-13-contract-test"
    entries = []
    for artifact in registry["artifacts"]:
        members = []
        for target in targets["artifacts"][artifact["id"]]["targets"]:
            member_id = target["member_id"]
            members.append(
                {
                    "snapshot_id": snapshot_id,
                    "source_manifest_id": f"{snapshot_id}:{artifact['id']}:{member_id}:aaaaaaaaaaaa",
                    "artifact_id": artifact["id"],
                    "member_id": member_id,
                    "registered_url": target["url"],
                    "final_url": target["url"],
                    "format": target["format"],
                    "units": artifact["units"],
                    "local_path": f"artifacts/{artifact['id']}/{member_id}.fixture",
                }
            )
        entries.append(
            {
                "artifact_id": artifact["id"],
                "availability": "downloaded",
                "requirement": artifact["requirement"],
                "member_count": len(members),
                "members": members,
            }
        )
    return {
        "schema_version": 1,
        "snapshot_id": snapshot_id,
        "state": "complete",
        "registry_id": registry["registry_id"],
        "artifacts": entries,
    }


class V3ContractBundleTests(TestCase):
    def test_complete_phase1_contract_bundle_is_valid(self) -> None:
        validate_v3_contract_files()

    def test_scope_keeps_native_iso_ne_measures_and_periods_distinct(self) -> None:
        scope = _load("v3_scope.json")
        self.assertEqual("ISO_NE_SYSTEM", scope["region"]["id"])
        self.assertEqual("ISNE", scope["region"]["eia930_respondent"])
        self.assertEqual("not_assessable", scope["forward_horizon"]["unsupported_year_policy"])
        self.assertTrue(
            {
                "icr_mw",
                "hqicc_mw",
                "net_icr_mw",
                "representative_net_icr_mw",
                "cso_mw",
            }
            <= set(scope["measure_contracts"])
        )
        self.assertIn("capacity_commitment_period", scope["time_contract"])
        self.assertFalse(scope["measure_contracts"]["nameplate_mw"]["allowed_as_planning_capacity"])

    def test_component_map_assigns_one_explicit_status_to_every_component(self) -> None:
        component_map = _load("v3_component_map.json")
        allowed = set(component_map["allowed_statuses"])
        components = component_map["components"]
        self.assertEqual(len(components), len({row["id"] for row in components}))
        self.assertTrue(all(row["status"] in allowed for row in components))
        self.assertTrue(all(row["required_change"] for row in components))


class V3RegistryQuarantineTests(TestCase):
    def setUp(self) -> None:
        self.registry = _load("v3_source_registry.json")
        self.targets = _load("v3_acquisition_targets.json")

    def test_frozen_v3_registry_passes_quarantine(self) -> None:
        validate_v3_registry_and_targets(
            self.registry,
            self.targets,
            snapshot_id="v3-2026-07-13",
        )

    def test_pjm_artifact_is_rejected(self) -> None:
        contaminated = deepcopy(self.registry)
        contaminated["artifacts"][0]["id"] = "pjm_hourly"
        with self.assertRaisesRegex(V3ContractError, "quarantined token"):
            validate_v3_registry_and_targets(contaminated, self.targets)

    def test_pjm_capacity_unit_is_rejected(self) -> None:
        contaminated = deepcopy(self.registry)
        contaminated["artifacts"][0]["units"] = ["MW UCAP"]
        with self.assertRaisesRegex(V3ContractError, "UCAP"):
            validate_v3_registry_and_targets(contaminated, self.targets)

    def test_pjm_source_host_is_rejected(self) -> None:
        contaminated = deepcopy(self.targets)
        contaminated["artifacts"]["iso_ne_celt_2026"]["targets"][0]["url"] = (
            "https://www.pjm.com/report.xlsx"
        )
        with self.assertRaisesRegex(V3ContractError, "quarantined source host"):
            validate_v3_registry_and_targets(self.registry, contaminated)

    def test_eia_target_must_explicitly_use_isne(self) -> None:
        contaminated = deepcopy(self.targets)
        contaminated["artifacts"]["eia930_isne_hourly_2020_2025"]["targets"][0][
            "respondent"
        ] = "PJM"
        with self.assertRaisesRegex(V3ContractError, "respondent ISNE"):
            validate_v3_registry_and_targets(self.registry, contaminated)

    def test_v2_snapshot_name_is_rejected_before_acquisition(self) -> None:
        with self.assertRaisesRegex(V3ContractError, "snapshot_id"):
            validate_v3_registry_and_targets(
                self.registry,
                self.targets,
                snapshot_id="v2-2026-07-13",
            )

    def test_acquisition_calls_v3_guard_before_any_network_or_partial_write(self) -> None:
        output_root = ROOT / "data" / "cache" / f"v3-guard-test-{uuid4().hex}"
        self.addCleanup(lambda: shutil.rmtree(output_root, ignore_errors=True))
        with self.assertRaisesRegex(V3ContractError, "snapshot_id"):
            acquire_snapshot(
                "v2-2026-07-13",
                registry_path=ROOT / "configs" / "v3_source_registry.json",
                targets_path=ROOT / "configs" / "v3_acquisition_targets.json",
                output_root=output_root / "snapshots",
                cache_root=output_root / "content",
                transport=lambda *_args: self.fail("network must not run before the V3 guard"),
            )
        self.assertFalse(output_root.exists())


class V3SnapshotQuarantineTests(TestCase):
    def test_valid_v3_snapshot_index_passes(self) -> None:
        validate_v3_snapshot_index(_valid_snapshot_index())

    def test_v2_snapshot_is_rejected(self) -> None:
        index = _valid_snapshot_index()
        index["snapshot_id"] = "v2-2026-07-13"
        with self.assertRaisesRegex(V3ContractError, "snapshot_id"):
            validate_v3_snapshot_index(index)

    def test_legacy_final_url_is_rejected(self) -> None:
        index = _valid_snapshot_index()
        index["artifacts"][0]["members"][0]["final_url"] = "https://www.pjm.com/legacy.json"
        with self.assertRaisesRegex(V3ContractError, "quarantined source host"):
            validate_v3_snapshot_index(index)

    def test_legacy_capacity_units_are_rejected(self) -> None:
        index = _valid_snapshot_index()
        index["artifacts"][0]["members"][0]["units"] = ["MW UCAP"]
        with self.assertRaisesRegex(V3ContractError, "UCAP"):
            validate_v3_snapshot_index(index)

    def test_unknown_snapshot_member_is_rejected(self) -> None:
        index = _valid_snapshot_index()
        index["artifacts"][0]["members"][0]["member_id"] = "v2_member"
        with self.assertRaisesRegex(V3ContractError, "member IDs"):
            validate_v3_snapshot_index(index)

    def test_non_isne_eia_payload_is_rejected(self) -> None:
        index = _valid_snapshot_index()
        eia_member = index["artifacts"][0]["members"][0]
        root = ROOT / "data" / "cache" / f"v3-contract-test-{uuid4().hex}"
        payload_path = root / eia_member["local_path"]
        payload_path.parent.mkdir(parents=True)
        payload_path.write_text(
            json.dumps({"response": {"data": [{"respondent": "PJM"}]}}),
            encoding="utf-8",
        )
        self.addCleanup(lambda: shutil.rmtree(root, ignore_errors=True))
        with self.assertRaisesRegex(V3ContractError, "non-ISNE"):
            validate_v3_snapshot_index(index, snapshot_root=root)


class V3EiaAcquisitionTests(TestCase):
    def test_raw_eia_acquisition_forwards_isne_respondent(self) -> None:
        target = _load("v3_acquisition_targets.json")["artifacts"][
            "eia930_isne_hourly_2020_2025"
        ]["targets"][0]
        payload = {"response": {"data": [{"respondent": "ISNE"}]}}
        with (
            patch.dict(os.environ, {"EIA_API_KEY": "fixture-key"}),
            patch(
                "grid_stress_test.ingestion.eia930.Eia930Client.fetch_region_data",
                return_value=payload,
            ) as fetch,
        ):
            response = _download_eia930(target)

        self.assertIn(b'"ISNE"', response.content)
        self.assertEqual("ISNE", fetch.call_args.kwargs["respondent"])

    def test_binary_transport_does_not_negotiate_nerc_json_wrapper(self) -> None:
        class Response:
            headers = type("Headers", (), {"get_content_type": lambda self: "application/pdf"})()

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def read(self):
                return b"%PDF-1.7"

            def geturl(self):
                return "https://prod.nerc.com/report.pdf"

        with patch("grid_stress_test.acquisition.urlopen", return_value=Response()) as open_url:
            _default_transport("https://prod.nerc.com/report.pdf", 30.0)

        request = open_url.call_args.args[0]
        self.assertNotIn("application/json", request.get_header("Accept"))


class V3CliDefaultsTests(TestCase):
    def test_acquire_defaults_to_frozen_v3_registry_and_cache(self) -> None:
        completed = {
            "snapshot_id": "v3-2026-07-13",
            "state": "complete",
            "summary": {"downloaded_members": 19},
        }
        with patch("sys.argv", ["grid-stress-test", "acquire", "--all", "--snapshot-id", "v3-2026-07-13"]):
            with patch("grid_stress_test.acquisition.acquire_snapshot", return_value=completed) as acquire:
                cli_main()

        self.assertEqual(Path("configs/v3_source_registry.json"), acquire.call_args.kwargs["registry_path"])
        self.assertEqual(Path("configs/v3_acquisition_targets.json"), acquire.call_args.kwargs["targets_path"])
        self.assertEqual(Path("data/cache/v3_acquisition"), acquire.call_args.kwargs["cache_root"])
