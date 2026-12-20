"""Phase 5.1 后端联调回归。"""

import json
import unittest
from math import fsum
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend import api
from backend.service import Baselines
from scripts.phase51_fixtures import make


class Integration(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(api.app)

    def submit(self, data, url="compare", status=200):
        response = self.client.post("/api/" + url, json=data)
        self.assertEqual(response.status_code, status, response.text[:160])
        return response.json()

    def issue(self, data, code, path, url="compare"):
        err = self.submit(data, url, 422)["error"]
        self.assertEqual(set(err), {"code", "message", "field", "details"})
        self.assertEqual((err["code"], err["field"]), (code, path))
        self.assertTrue(err["message"])
        self.assertNotIn("PRIVATE", str(err))

    def test_amount(self):
        for value in (-1, "5", {"PRIVATE": [-1]}, {}):
            with self.subTest(value=value):
                data = make("classroom")
                data["baseline"]["candidate"].pop("donation_base_rate")
                data["baseline"]["donation_yuan"] = value
                self.issue(data, "INVALID_DONATION_AMOUNT", "baseline.donation_yuan")
        data = make("classroom")
        data["baseline"]["donation_yuan"] = 10
        self.issue(data, "INVALID_CANDIDATE", "baseline.candidate.donation_base_rate")

    def test_intensity(self):
        for section in ("baseline", "policy"):
            for value in (-1, None, "2"):
                data = make("gift")
                data[section]["intensity"] = value
                self.issue(data, "INVALID_DONATION_INTENSITY", section + ".intensity")
        data = make("invalid", level="full")
        data["third"] = data.pop("policy")
        data["secondary"] = {"medical_standard": 1000}
        self.issue(data, "INVALID_DONATION_INTENSITY", "third.intensity", "interaction")
        data.pop("secondary")
        data["experiments"] = [dict(id="gift", changes=data.pop("third"))]
        self.issue(
            data,
            "INVALID_DONATION_INTENSITY",
            "experiments.0.changes.intensity",
            "experiments",
        )

    def test_tax_type_order_range(self):
        for value, code, suffix in [
            ("0.2", "PARAMETER_TYPE", ".2"),
            (True, "PARAMETER_TYPE", ".2"),
            (0.27, "TAX_RATE_RANGE", ""),
            (0.1, "TAX_RATE_ORDER", ""),
        ]:
            data = make("tax")
            data["policy"]["rates"][2] = value
            self.issue(data, "INVALID_" + code, "policy.rates" + suffix)
        data = make("tax")
        data["baseline"]["rates"] = "PRIVATE"
        self.issue(data, "INVALID_PARAMETER_TYPE", "baseline.rates")

    def test_other_fields(self):
        for section, key, value, code in [
            ("policy", "medical_standard", -1, "INVALID_MEDICAL_STANDARD"),
            ("policy", "thresholds", [1, 1, 2, 3], "INVALID_THRESHOLDS"),
            ("baseline", "spending_fraction", 1.5, "INVALID_CONSUMPTION"),
            ("baseline", "debt_half_width", -1, "INVALID_DEBT"),
            ("policy", "strength", 1, "UNSUPPORTED_POLICY"),
        ]:
            data = make("gift")
            data[section][key] = value
            self.issue(
                data, code, section if key == "strength" else section + "." + key
            )
        data = make("gift")
        data["households"][2]["epsilon"] = 0.9
        self.issue(data, "INVALID_DEBT", "households.2.epsilon")

    def test_summary_contract(self):
        data = make("classroom", 100, 50)
        small = self.submit(data)
        data.pop("output_level")
        large = self.submit(data)
        self.assertEqual(large["outputLevel"], "full")
        self.assertEqual(small["funding"], large["funding"])
        self.assertEqual(len(small["policyEffects"]["current_group"]), 51)
        for scenario in ("baseline", "intervention"):
            self.assertEqual(len(small[scenario]), 51)
            self.assertEqual(len(small["funding"][scenario]), 50)
            for y, (f, full) in enumerate(
                zip(small[scenario], large[scenario], strict=True)
            ):
                self.assertEqual(f["year"], y)
                self.assertNotIn("charts", f)
                self.assertEqual(
                    [g["id"] for g in f["groups"]],
                    ["low", "lower_mid", "mid", "upper_mid", "high"],
                )
                for key in (
                    "totalAssets",
                    "totalNetWealthWan",
                    "totalIncome",
                    "totalPopulation",
                    "totalHouseholds",
                    "socialSecurityFund",
                    "socialSecurityUse",
                    "medicalBalance",
                ):
                    self.assertEqual(f[key], full[key])
                for g, h in zip(f["groups"], full["groups"], strict=True):
                    for key in (
                        "population",
                        "populationShare",
                        "households",
                        "incomeTotal",
                        "assets",
                        "netWealthWan",
                        "wealthShare",
                        "socialSecurityIncome",
                    ):
                        self.assertEqual(g[key], h[key])
                    self.assertFalse(g["socialSecurityFund"]["available"])
                    self.assertEqual(len(g.get("behavior", {})), 11 if y else 0)
                if not y:
                    self.assertFalse(f["behaviorAvailable"])
                    self.assertFalse(f["totalIncome"]["available"])
                    continue
                flow = small["funding"][scenario][y - 1]
                self.assertEqual(flow["year"], y)
                self.assertEqual(
                    flow["government"]["medicalActualPayment"], f["socialSecurityUse"]
                )
                self.assertEqual(
                    flow["government"]["newMedicalAllocation"], f["socialSecurityFund"]
                )
                self.assertEqual(
                    flow["charity"]["newDonations"]["value"], f["donation"]["value"]
                )
                self.assertAlmostEqual(
                    fsum(g["populationShare"] for g in f["groups"]), 1
                )

    def test_zero_and_empty(self):
        zero = self.submit(make("zero"))["baseline"][0]
        self.assertFalse(zero["wealthSharesVisualizable"])
        for g in zero["groups"]:
            self.assertIsNone(g["wealthShare"])
            self.assertTrue(g["wealthShareReason"])
        empty = self.submit(make("empty"))
        self.assertTrue(empty["baseline"][1]["groups"][0]["empty"])
        self.assertFalse(
            empty["funding"]["baseline"][0]["government"]["perEligibleHousehold"][
                "available"
            ]
        )

    def test_policy_timing(self):
        for case in ("tax", "gift", "unchanged", "timing"):
            data = make(case)
            d = self.submit(data)
            k = data["intervention_year"] + 1
            a, b = d["baseline"], d["intervention"]
            self.assertEqual(a[:k], b[:k])
            if case == "unchanged":
                self.assertEqual(a, b)
            else:
                self.assertNotEqual(a[k]["tax"], b[k]["tax"])

    def test_eviction(self):
        with patch.object(api, "cache", Baselines()):
            data = make("gift")
            data["cache"] = True
            for seed in range(3):
                data["seed"] = seed
                self.assertEqual(self.submit(data)["cache"], "miss")
            self.assertEqual(len(api.cache.paths), 2)
            self.assertEqual(len(api.cache.responses), 2)
            self.assertEqual(self.submit(data)["cache"], "hit")

    def test_documented_requests(self):
        root = Path(__file__).resolve().parents[1]
        doc = (root / "docs/PHASE5_FRONTEND_INTEGRATION.md").read_text(encoding="utf8")
        minimal = json.loads(doc.split("```json")[1].split("```")[0])
        self.assertEqual(len(self.submit(minimal)["baseline"]), 2)
        request = json.loads((root / "examples/phase421-request.json").read_bytes())
        self.assertEqual(
            self.submit(request),
            json.loads((root / "examples/phase421-response.json").read_bytes()),
        )

    def test_aliases_and_units(self):
        aliases = self.client.get("/api/parameters").json()["capabilities"]["aliases"]
        for key, value in {
            "strength": "intensity",
            "amount": "donation_yuan",
            "intervention": "intervention_year",
            **{f"tax{i}": f"rates.{i}" for i in range(5)},
            **{f"tax{i}Limit": f"thresholds.{i}" for i in range(4)},
        }.items():
            self.assertEqual(aliases[key], value)
        data = make("tax")
        data["policy"]["thresholds"] = [35000, 140000, 290000, 400000]
        data["baseline"]["candidate"].pop("donation_base_rate")
        data["baseline"]["donation_yuan"] = 500
        out = self.submit(data)
        self.assertEqual(out["metadata"]["settings"]["policy"], data["policy"])
        self.assertEqual(out["baseline"][1]["behavior"]["donationBase"]["value"], 500)
        self.assertEqual(
            out["baseline"][1]["behavior"]["donationBase"]["unit"], "CNY/year"
        )
