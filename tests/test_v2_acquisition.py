from __future__ import annotations

from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

from grid_stress_test.acquisition import (
    DownloadError,
    DownloadResponse,
    SnapshotIncompleteError,
    SnapshotIntegrityError,
    acquire_snapshot,
    verify_snapshot,
)


PDF = b"%PDF-1.7\nsmall offline acquisition fixture\n%%EOF\n"
XLSX = b"PK\x03\x04small-offline-xlsx-fixture"


class V2AcquisitionTests(TestCase):
    def setUp(self) -> None:
        self.root = Path("data/cache") / f"acquisition-test-{uuid4().hex}"
        self.root.mkdir(parents=True)
        self.registry_path = self.root / "registry.json"
        self.targets_path = self.root / "targets.json"
        self.registry = {
            "registry_id": "test-registry",
            "artifacts": [
                {
                    "id": "direct_pdf", "organization": "TEST", "family": "report",
                    "requirement": "required", "availability": "published",
                    "artifact_url": "https://example.test/report.pdf", "source_page_url": "https://example.test",
                    "published_on": "2026-01-01", "format": "pdf", "scope": "test", "period": "2026",
                    "units": ["none"],
                },
                {
                    "id": "dynamic_xlsx", "organization": "TEST", "family": "table",
                    "requirement": "context", "availability": "published_dynamic_link",
                    "artifact_url": None, "source_page_url": "https://example.test",
                    "published_on": None, "format": "xlsx", "scope": "test", "period": "2026",
                    "units": ["MW"],
                },
                {
                    "id": "future_result", "organization": "TEST", "family": "outcome",
                    "requirement": "required", "availability": "not_yet_published",
                    "artifact_url": None, "source_page_url": "https://example.test",
                    "published_on": None, "format": "pdf", "scope": "test", "period": "future",
                    "units": ["MW"], "notes": "not assessable",
                },
            ],
        }
        self.targets = {
            "registry_id": "test-registry",
            "artifacts": {
                "dynamic_xlsx": {
                    "targets": [{"member_id": "table", "url": "https://example.test/table.xlsx", "format": "xlsx"}]
                }
            },
        }
        self._write_inputs()

    def tearDown(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)

    def _write_inputs(self) -> None:
        self.registry_path.write_text(json.dumps(self.registry), encoding="utf-8")
        self.targets_path.write_text(json.dumps(self.targets), encoding="utf-8")

    def test_complete_snapshot_is_immutable_verifiable_and_reused(self) -> None:
        calls: list[str] = []

        def transport(url: str, _timeout: float) -> DownloadResponse:
            calls.append(url)
            content = PDF if url.endswith(".pdf") else XLSX
            return DownloadResponse(content, url + "?temporary-signature=ignored", None)

        index = acquire_snapshot(
            "fixture-v2", registry_path=self.registry_path, targets_path=self.targets_path,
            output_root=self.root / "snapshots", cache_root=self.root / "content-cache", transport=transport,
        )
        self.assertEqual(3, index["summary"]["registry_artifacts"])
        self.assertEqual(2, index["summary"]["downloaded_artifacts"])
        self.assertEqual(2, index["summary"]["downloaded_members"])
        self.assertEqual(1, index["summary"]["explicitly_unavailable_artifacts"])
        self.assertEqual(2, len(calls))
        downloaded = index["artifacts"][0]["members"][0]
        self.assertNotIn("?", downloaded["final_url"])
        self.assertEqual(sha256(PDF).hexdigest(), downloaded["sha256"])

        repeated = acquire_snapshot(
            "fixture-v2", registry_path=self.registry_path, targets_path=self.targets_path,
            output_root=self.root / "snapshots", cache_root=self.root / "content-cache",
            transport=lambda *_args: self.fail("accepted snapshot must be verified, not downloaded again"),
        )
        self.assertEqual(index["snapshot_id"], repeated["snapshot_id"])

    def test_corruption_is_detected(self) -> None:
        index = acquire_snapshot(
            "corrupt-v2", registry_path=self.registry_path, targets_path=self.targets_path,
            output_root=self.root / "snapshots", cache_root=self.root / "content-cache",
            transport=lambda url, _timeout: DownloadResponse(PDF if url.endswith(".pdf") else XLSX, url),
        )
        path = self.root / "snapshots" / "corrupt-v2" / index["artifacts"][0]["members"][0]["local_path"]
        path.write_bytes(path.read_bytes() + b"changed")
        with self.assertRaises(SnapshotIntegrityError):
            verify_snapshot(self.root / "snapshots" / "corrupt-v2" / "snapshot-index.json")

    def test_secret_in_source_bytes_is_rejected_and_failure_is_redacted(self) -> None:
        secret = "fixture-super-secret"
        with patch.dict(os.environ, {"EIA_API_KEY": secret}):
            with self.assertRaisesRegex(SnapshotIntegrityError, "credential value"):
                acquire_snapshot(
                    "secret-v2", registry_path=self.registry_path, targets_path=self.targets_path,
                    output_root=self.root / "snapshots", cache_root=self.root / "content-cache",
                    transport=lambda url, _timeout: DownloadResponse(PDF + secret.encode() if url.endswith(".pdf") else XLSX, url),
                )
        failure = json.loads((self.root / "snapshots" / ".secret-v2.partial" / "acquisition-failure.json").read_text())
        self.assertNotIn(secret, json.dumps(failure))

    def test_interrupted_run_reuses_verified_partial_members(self) -> None:
        def first_transport(url: str, _timeout: float) -> DownloadResponse:
            if url.endswith(".xlsx"):
                raise DownloadError("temporary outage")
            return DownloadResponse(PDF, url)

        with self.assertRaises(SnapshotIncompleteError):
            acquire_snapshot(
                "resume-v2", registry_path=self.registry_path, targets_path=self.targets_path,
                output_root=self.root / "snapshots", cache_root=self.root / "content-cache",
                transport=first_transport, max_attempts=1,
            )

        calls: list[str] = []

        def resumed_transport(url: str, _timeout: float) -> DownloadResponse:
            calls.append(url)
            self.assertTrue(url.endswith(".xlsx"), "the completed PDF must be reused from the partial snapshot")
            return DownloadResponse(XLSX, url)

        index = acquire_snapshot(
            "resume-v2", registry_path=self.registry_path, targets_path=self.targets_path,
            output_root=self.root / "snapshots", cache_root=self.root / "content-cache",
            transport=resumed_transport, max_attempts=1,
        )
        self.assertEqual(["https://example.test/table.xlsx"], calls)
        self.assertEqual("complete", index["state"])


class V2AcquisitionConfigurationTests(TestCase):
    def test_every_dynamic_or_bundle_artifact_has_executable_targets(self) -> None:
        registry = json.loads(Path("configs/v2_source_registry.json").read_text(encoding="utf-8"))
        target_config = json.loads(Path("configs/v2_acquisition_targets.json").read_text(encoding="utf-8"))
        self.assertEqual(registry["registry_id"], target_config["registry_id"])
        configured = target_config["artifacts"]
        for artifact in registry["artifacts"]:
            needs_override = (
                artifact["availability"] == "published_dynamic_link"
                or artifact["format"] in {"artifact_bundle", "json_api"}
            )
            if needs_override:
                self.assertTrue(configured.get(artifact["id"], {}).get("targets"), artifact["id"])
        for specification in configured.values():
            for target in specification["targets"]:
                self.assertTrue(target["url"].startswith("https://"))
                self.assertNotIn("api_key", target["url"].lower())
