from __future__ import annotations

import json
from pathlib import Path
import unittest


class V2SourceRegistryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.registry = json.loads(Path("configs/v2_source_registry.json").read_text(encoding="utf-8"))
        cls.contracts = json.loads(Path("configs/v2_data_contracts.json").read_text(encoding="utf-8"))
        cls.by_id = {row["id"]: row for row in cls.registry["artifacts"]}

    def test_artifact_ids_are_unique_and_required_entries_are_resolvable(self) -> None:
        self.assertEqual(len(self.by_id), len(self.registry["artifacts"]))
        for row in self.registry["artifacts"]:
            self.assertIn(row["availability"], self.registry["availability_states"])
            if row["availability"] == "published":
                self.assertTrue(row["artifact_url"].startswith("https://"))
            if row["availability"] == "published_dynamic_link":
                self.assertTrue(row["source_page_url"].startswith("https://"))
                self.assertTrue(row["link_locator"])

    def test_every_model_input_is_registered(self) -> None:
        referenced = {artifact_id for ids in self.registry["model_input_map"].values() for artifact_id in ids}
        self.assertFalse(referenced.difference(self.by_id))

    def test_capacity_market_delivery_years_and_gaps_are_explicit(self) -> None:
        for artifact_id in ("pjm_bra_2025_2026_bundle", "pjm_bra_2026_2027_bundle", "pjm_bra_2027_2028_bundle", "pjm_planning_2028_2029_bundle"):
            self.assertIn(artifact_id, self.by_id)
        gap_text = " ".join(item["id"] for item in self.registry["known_gaps"])
        self.assertIn("gap_2029_2031_rpm_outcomes", gap_text)

    def test_contracts_prevent_unit_shortcuts(self) -> None:
        rules = " ".join(self.contracts["join_rules"])
        self.assertIn("NERC on-peak resources cannot be joined numerically to RPM UCAP", rules)
        self.assertIn("Generator nameplate and capability fields cannot populate UCAP", rules)
        requirement = self.contracts["contracts"]["pjm_capacity_requirement"]
        self.assertEqual("MW UCAP", requirement["units"]["reliability_requirement_ucap_mw"])
