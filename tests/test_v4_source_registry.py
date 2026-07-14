from __future__ import annotations

import json
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class V4SourceRegistryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.scope = json.loads((ROOT / "configs" / "v4_scope.json").read_text(encoding="utf-8"))
        self.registry = json.loads((ROOT / "configs" / "v4_source_registry.json").read_text(encoding="utf-8"))
        self.targets = json.loads((ROOT / "configs" / "v4_acquisition_targets.json").read_text(encoding="utf-8"))
        self.artifacts = {artifact["id"]: artifact for artifact in self.registry["artifacts"]}

    def test_target_contract_retains_unknown_geography(self) -> None:
        target = self.scope["company_target"]
        self.assertEqual(30000, target["compute_mw"])
        self.assertEqual("not published in the captured statement", target["geographic_scope"])
        self.assertIn("unallocated_or_geographically_unknown_mw", target["allocation_reconciliation"])

    def test_required_artifacts_have_automatic_targets(self) -> None:
        required = [artifact for artifact in self.registry["artifacts"] if artifact["requirement"] == "required"]
        for artifact in required:
            self.assertIn(artifact["id"], self.targets["artifacts"])
            self.assertIn("automatically_accessible", artifact["availability"])
            self.assertEqual(200, artifact["phase0_access_result"]["status"])

    def test_openai_site_input_is_explicitly_not_automatic(self) -> None:
        sites = self.artifacts["openai_stargate_named_sites"]
        self.assertEqual("manual_exception", sites["requirement"])
        self.assertEqual(403, sites["phase0_access_result"]["status"])
        self.assertIn("not_assessable", sites["policy"])


if __name__ == "__main__":
    unittest.main()
