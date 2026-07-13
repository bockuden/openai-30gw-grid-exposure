from __future__ import annotations

import json
from pathlib import Path
import unittest


class V2ScopeContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.scope = json.loads(Path("configs/v2_scope.json").read_text(encoding="utf-8"))

    def test_scope_is_pjm_rto_and_has_required_historical_evaluations(self) -> None:
        self.assertEqual("PJM_RTO", self.scope["region"]["id"])
        ids = {row["id"] for row in self.scope["historical_evaluations"]}
        self.assertEqual({"V2-DEMAND-01", "V2-DEMAND-02", "V2-SUPPLY-01", "V2-FULL-01"}, ids)

    def test_unsupported_forward_years_are_not_assessable(self) -> None:
        self.assertEqual("not_assessable", self.scope["forward_horizon"]["unsupported_year_policy"])

    def test_unit_contract_prohibits_nameplate_as_firm_capacity(self) -> None:
        self.assertFalse(self.scope["measure_contracts"]["nameplate_mw"]["allowed_as_firm_capacity"])
        rules = " ".join(self.scope["compatibility_rules"])
        self.assertIn("Peak MW cannot be subtracted directly from UCAP MW", rules)

    def test_claim_contract_prohibits_blackout_interpretation(self) -> None:
        prohibited = " ".join(self.scope["claim_policy"]["prohibited"]).lower()
        self.assertIn("probability of blackout", prohibited)
        self.assertTrue(self.scope["substantive_result_gate"]["requires_nonillustrative_capacity_input"])
