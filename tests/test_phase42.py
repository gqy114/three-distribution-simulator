"""Phase 4.2 候选机制。所有外部金额、家庭与指数化率仅用于测试。"""

import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from backend.api import app
from backend.candidate import consume, property_income
from backend.experiment_store import (
    capture_experiment,
    load_experiment,
    save_experiment,
)
from backend.requests import Comparison
from backend.service import Baselines, calculate
from backend.simulation import simulate, tax_thresholds_for
from scripts.phase42_experiments import cases, results


class CandidateTests(unittest.TestCase):
    def setUp(self):
        self.data = cases()["teacher_recommended_candidate"]
        self.data.update(years=2, intervention_year=0)
        self.b = self.data["baseline"]
        self.c = self.b["candidate"]
        self.h, self.a, self.s = Comparison.model_validate(self.data).inputs()
        self.low = replace(self.h[0], labor0=0, savings=0, fixed_assets=0)
        self.high = replace(self.h[-1], labor0=100000, savings=0, fixed_assets=0)

    def path(self, *sample):
        h, a, s = Comparison.model_validate(self.data).inputs()
        return simulate(sample or h, a, s)

    def test_bases(self):
        for debt, want in [
            (0, 20000),
            (300000, 14000),
            (800000, 4000),
            (1000000, 0),
            (1200000, 0),
        ]:
            self.assertEqual(property_income(200000, 800000, debt, "net_wealth"), want)
        self.assertEqual(property_income(200000, 800000, 300000, "gross_assets"), 20000)
        self.assertEqual(property_income(200000, 800000, 300000, "fixed_assets"), 16000)
        self.assertEqual(property_income(200000, 0, 0, "fixed_assets"), 0)
        self.assertEqual(property_income(0, 0, 500, "net"), -10)

    def test_next_opening(self):
        first, last = self.path(self.high)
        a, b = first.households[0], last.households[0]
        self.assertEqual(a.property_income, 0)
        self.assertAlmostEqual(b.property_income, 0.02 * a.wealth)
        self.assertAlmostEqual(b.income, 105000 + b.property_income)
        self.assertEqual([a.donation, b.donation], [2000, 2250])

    def test_exemption(self):
        for labor, expected in [(59999, 0), (60000, 0), (60001, 0.05)]:
            row = self.path(replace(self.low, labor0=labor))[0].households[0]
            self.assertAlmostEqual(row.tax, expected)

    def test_marginal_continuity(self):
        for i, (k, tax) in enumerate(
            zip(self.b["thresholds"], (1800, 12600, 43800, 79800))
        ):
            for step in (-0.01, 0, 0.01):
                r = self.path(replace(self.low, labor0=60000 + k + step))[0].households[
                    0
                ]
                self.assertAlmostEqual(
                    r.tax, tax + step * self.b["rates"][i + int(step > 0)]
                )

    def test_split(self):
        h = replace(self.high, fixed_assets=100000)
        r = self.path(h)[0].households[0]
        self.assertEqual((r.capital_tax, r.tax, r.tax_saving), (400, 2400, 200))
        self.c["capital_tax_rate"] = 0
        for mode in ("labor_only", "labor_capital"):
            self.b["tax_base"] = mode
            self.assertEqual(self.path(h)[0].households[0].tax, 2000)

    def test_cross_deduction(self):
        self.b["intensity"] = 16
        row = self.path(replace(self.high, labor0=560000))[0].households[0]
        self.assertEqual(
            (row.pre_base, row.donation, row.tax, row.tax_saving),
            (500000, 400000, 8200, 99600),
        )

    def test_indexing(self):
        self.c.update(tax_growth=0.02, exemption_growth=0.01)
        s = Comparison.model_validate(self.data).inputs()[2]
        self.assertEqual(tax_thresholds_for(s, 2)[0], 36720)
        self.assertEqual(self.path(self.high)[1].households[0].pre_base, 44400)
        self.c.pop("tax_growth")
        self.c.update(exemption_growth=0, exemption_schedule=[60000, 90000])
        self.b["tax_threshold_schedule"] = [
            self.b["thresholds"],
            [5000, 10000, 30000, 40000],
        ]
        r = self.path(self.high)[1].households[0]
        self.assertEqual((r.pre_base, r.tax - r.capital_tax), (15000, 1600))
        self.c["tax_growth"] = 0
        with self.assertRaises(ValueError):
            self.path()

    def test_invalid(self):
        for key, value in [
            ("tax_growth", -1),
            ("tax_growth", 1e308),
            ("exemption_growth", -2),
            ("exemption_schedule", [1]),
            ("capital_tax_rate", 1.2),
            ("minimum_consumption", -1),
            ("donation_base_rate", -1),
            ("deduction_basis", "primary_income"),
        ]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.data["years"] = 50
                self.b["candidate"] = dict(self.c, **{key: value})
                self.path()
        self.b["candidate"] = self.c
        for key, value in [
            ("thresholds", [1, 1, 3, 5]),
            ("rates", [0, 0.1, 0.2, 0.3, 0.5]),
            ("donation_yuan", 100),
        ]:
            with self.assertRaises(ValueError):
                self.data["baseline"] = dict(self.b, **{key: value})
                self.path()

    def test_consumption(self):
        c = replace(self.s.rules.candidate, minimum_consumption=100)
        for y, s, out in [
            (200, 0, (120, 120, 0)),
            (30, 80, (100, 100, 70)),
            (30, 20, (100, 50, 20)),
            (0, 0, (100, 0, 0)),
            (-10, 40, (100, 30, 30)),
        ]:
            self.assertEqual(consume(y, s, 0.6, c), out)
        self.assertEqual(
            consume(30, 80, 0.6, replace(c, allow_savings_drawdown=False)), (100, 30, 0)
        )
        self.assertEqual(
            consume(30, 80, 0.6, replace(c, minimum_consumption=0)), (18, 18, 0)
        )
        with self.assertRaises(ArithmeticError):
            consume(-10, 9, 0.6, c)

    def test_priority_and_existing_savings(self):
        self.b["intensity"] = 200
        for balance in [0, 10000]:
            h = replace(self.high, savings=balance)
            self.c["priority"] = "donation_first"
            gift = self.path(h)[0].households[0]
            self.c["priority"] = "basic_first"
            basic = self.path(h)[0].households[0]
            self.assertAlmostEqual(gift.donation - basic.donation, 50000)
            self.assertLess(gift.consumption, 50000)
            self.assertGreaterEqual(basic.consumption, 50000)
            self.assertEqual(gift.tax, gift.capital_tax)
            self.assertAlmostEqual(gift.household.savings, 0)
            self.assertAlmostEqual(
                gift.donation + gift.consumption + gift.tax, gift.income + balance
            )

    def test_basic_protected_without_drawdown(self):
        self.c.update(priority="basic_first", allow_savings_drawdown=False)
        self.b["intensity"] = 200
        r = self.path(replace(self.high, savings=100000))[0].households[0]
        self.assertGreaterEqual(r.consumption, 50000)
        self.assertEqual(r.drawdown, 0)
        self.assertGreaterEqual(r.household.savings, 100000)

    def test_depletion_and_weighted_shortfall(self):
        self.data["households"] = [
            dict(
                self.data["households"][0],
                weight=3,
                savings=100,
                labor0=0,
                fixed_assets=0,
            )
        ]
        out = calculate(Comparison.model_validate(self.data), Baselines())
        first, second = [x["behavior"] for x in out["baseline"][1:]]
        self.assertEqual(first["savingsDrawdown"]["value"], 300)
        self.assertEqual(first["exhaustedHouseholds"]["value"], 3)
        self.assertEqual(second["actualConsumption"]["value"], 0)
        self.assertEqual(second["shortfallHouseholds"]["value"], 3)
        self.assertEqual(second["shortfallShare"]["value"], 1)
        self.assertEqual(second["consumptionShortfall"]["value"], 150000)
        self.assertEqual(
            out["funding"]["baseline"][1]["government"]["perEligibleHousehold"][
                "value"
            ],
            0,
        )

    def test_medical_and_carry(self):
        for opening, expected, closing in [
            (6000, 1500, 0),
            (400, 100, 0),
            (20000, 1500, 14000),
        ]:
            self.data["accounts"]["medical"] = opening
            y, z = self.path(self.low, replace(self.low, id="other", weight=3))
            self.assertEqual([r.medical for r in y.households], [expected, expected])
            self.assertEqual(y.accounts.medical, closing)
            self.assertEqual(z.accounts.medical, max(0, closing - 6000))
        self.data["policy"] = {"medical_standard": 2000}
        out = calculate(Comparison.model_validate(self.data), Baselines())
        self.assertEqual(
            out["funding"]["intervention"][0]["government"]["medicalDemand"]["value"],
            2000,
        )

    def test_charity_and_tax_ledger(self):
        a, b = self.path(self.high)
        self.assertEqual(a.accounts.charity, 2000)
        self.assertEqual(b.accounts.charity, 4250)
        self.assertEqual(a.accounts.medical, 200)
        self.assertEqual(a.accounts.government, 1800)
        first = self.path(replace(self.low, weight=4), self.high)[0]
        r = first.households[0]
        self.assertEqual((r.charity, r.medical, first.accounts.charity), (500, 50, 0))
        self.b["intensity"] = 0
        no = self.path(self.high)[0].households[0]
        self.assertEqual((no.donation, no.tax), (0, 2200))
        self.assertEqual(
            self.path(replace(self.high, labor0=50000))[0].households[0].donation, 0
        )

    def test_no_eligible(self):
        self.data["households"] = self.data["households"][-1:]
        entry = calculate(Comparison.model_validate(self.data), Baselines())["funding"][
            "baseline"
        ][0]
        for metric in [
            entry["government"]["paymentCoverage"],
            entry["charity"]["perEligibleHousehold"],
        ]:
            self.assertFalse(metric["available"])
            self.assertTrue(metric["reason"])

    def test_time_and_group_rates(self):
        self.c.update(minimum_consumption=0)
        for row, f in zip(
            self.path()[0].households, [0.9, 0.8, 0.7, 0.6, 0.5], strict=True
        ):
            self.assertAlmostEqual(
                row.consumption,
                f * (row.income - row.tax - row.donation + row.medical + row.charity),
            )
        self.data["years"] = 0
        self.assertEqual(self.path(), ())
        self.assertEqual(
            len(
                calculate(Comparison.model_validate(self.data), Baselines())["baseline"]
            ),
            1,
        )

    def test_replay(self):
        with TemporaryDirectory() as tmp:
            for data in cases().values():
                h, a, s = Comparison.model_validate(data).inputs()
                record = capture_experiment(
                    experiment_id="x",
                    name="x",
                    households=h,
                    accounts=a,
                    baseline=s,
                    intervention_year=15,
                    seed=42,
                )
                p = Path(tmp) / "exp.json"
                save_experiment(record, p)
                saved = load_experiment(p)
                self.assertEqual(saved.seed, 42)
                self.assertEqual(saved.rerun(h, a), simulate(h, a, s))

    def test_cache_and_output(self):
        self.data.update(cache=True, track=["4"])
        cache = Baselines()
        full = calculate(Comparison.model_validate(self.data), cache)
        self.data["output_level"] = "summary"
        small = calculate(Comparison.model_validate(self.data), cache)
        self.assertEqual((full["cache"], small["cache"]), ("miss", "hit"))
        self.assertEqual(
            full["baseline"][2]["behavior"], small["baseline"][2]["behavior"]
        )
        self.assertIn("behavior", full["baseline"][1]["groups"][0])
        for slim, detailed in zip(small["baseline"][1]["groups"], full["baseline"][1]["groups"], strict=True):
            self.assertIn("charityReceived", slim["behavior"])
            self.assertNotIn("capitalTax", slim["behavior"])
            for key, value in slim["behavior"].items():
                self.assertEqual(value, detailed["behavior"][key])
        self.assertEqual(full["metadata"]["ruleSet"], "candidate")
        self.assertIn("capitalTax", full["tracking"]["baseline"]["4"][1]["flows"])
        for k, v in [
            ("minimum_consumption", 0),
            ("tax_growth", 0.01),
            ("donation_base_rate", 0.08),
            ("priority", "basic_first"),
            ("capital_tax_rate", 0),
            ("exemption", 0),
            ("allow_savings_drawdown", False),
            ("exemption_growth", 0.03),
        ]:
            self.b["candidate"] = dict(self.c, **{k: v})
            self.assertEqual(
                calculate(Comparison.model_validate(self.data), cache)["cache"], "miss"
            )

    def test_http_permissions_and_interaction(self):
        client = TestClient(app)
        params = client.get("/api/parameters").json()["parameters"]
        for p in params:
            self.assertTrue(p["affects"] and p["ruleStatus"])
            if p["key"].startswith("baseline.candidate."):
                self.assertEqual(p["visibility"], "professional")
                self.assertFalse(p["supportsIntervention"])
        self.assertEqual(client.post("/api/compare", json=self.data).status_code, 200)
        self.assertEqual(
            client.post(
                "/api/compare", json=dict(self.data, policy={"candidate": self.c})
            ).status_code,
            422,
        )
        self.data["third"] = self.data.pop("policy")
        self.data["secondary"] = {"rates": [0.06, 0.11, 0.2, 0.3, 0.35]}
        out = client.post("/api/interaction", json=self.data)
        self.assertEqual(out.status_code, 200)
        self.assertTrue(
            any("所得税" in x["text"] for x in out.json()["interpretation"])
        )

    def test_long_term(self):
        x = list(results())
        self.assertEqual(x, list(results()))
        self.assertAlmostEqual(x[0]["wealth"], 31205088.65259087)
        self.assertLess(x[2]["taxes"], x[1]["taxes"])
        self.assertGreater(x[3]["shortfall"], x[1]["shortfall"])
        self.assertEqual(x[4]["gifts"], 25000)
        self.assertTrue(all(case["error"] < 1e-6 for case in x))
        for year in self.path():
            for row in year.households:
                h = row.household
                self.assertAlmostEqual(
                    row.wealth,
                    h.savings
                    + h.fixed_assets * (1 if h.group in ("low", "high") else 0.7),
                )
