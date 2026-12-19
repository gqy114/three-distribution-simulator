"""PR #11 focused P1/P2 review probes (feature-detected).

P1: savings competition, split labour/capital tax + cross-bracket donation,
    long-run sector conservation.
P2: archive restore, cache isolation, parameter status isolation,
    summary/full contract, wealth-basis permission.

Expected values are hand-written in this file; no production formula is used
as the oracle. On main/PR #9 the whole class skips explicitly.
"""

import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

import backend as backend_pkg
EXAMPLE = (Path(backend_pkg.__file__).resolve().parents[1]
           / "examples/phase42-test.json")

try:
    from backend.candidate import Candidate
    from backend.experiment_store import (
        DonationPolicy, capture_experiment, load_experiment, save_experiment,
    )
    from backend.requests import Comparison
    from backend.simulation import (
        Accounts, CandidateRules, HouseholdAgent, Scenario, simulate,
    )
    HAS = True
except Exception:
    HAS = False

RATES = (0.05, 0.10, 0.20, 0.30, 0.35)
THRESHOLDS = (36000.0, 144000.0, 300000.0, 420000.0)


def oracle_tax(base, thresholds=THRESHOLDS, rates=RATES):
    if base <= 0:
        return 0.0
    total, lower = 0.0, 0.0
    for index, rate in enumerate(rates):
        upper = base if index == len(rates) - 1 else min(base, thresholds[index])
        if upper > lower:
            total += rate * (upper - lower)
        if index < len(rates) - 1:
            lower = thresholds[index]
    return total


def candidate(**kw):
    data = dict(exemption=60000.0, exemption_unit="household_year",
                exemption_growth=0.0, capital_tax_rate=0.0,
                minimum_consumption=0.0, allow_savings_drawdown=True,
                priority="basic_first", deduction_basis="labor",
                tax_growth=0.0, donation_base_rate=None)
    data.update(kw)
    return Candidate(**data)


def rules(cand, **kw):
    data = dict(thresholds=THRESHOLDS, wealth_basis="net_wealth",
                debt_half_width=0.0, tax_base="labor_only",
                deduction="same_year_no_carry", tax_schedule="five_bracket",
                medical_standard=1500.0, medical_scope="low",
                medical_surplus="carry", charity="reserve",
                spending_fraction=0.6,
                donation_funding="liquid_before_deduction", candidate=cand)
    data.update(kw)
    return CandidateRules(**data)


def sample():
    return (
        HouseholdAgent("low", "low", 1, 1.0, 20000.0, 0.0, 0.0, 0.0),
        HouseholdAgent("mid", "mid", 1, 1.0, 120000.0, 20000.0, 80000.0, 0.0),
        HouseholdAgent("high", "high", 1, 1.0, 250000.0, 50000.0, 100000.0, 0.0),
    )


@unittest.skipUnless(HAS, "PR #11 candidate backend not present")
class PR11P1P2Tests(unittest.TestCase):
    def test_p11_01_savings_competition_no_double_spend(self):
        high = HouseholdAgent("high", "high", 1, 1.0, 100000.0, 0.0, 0.0, 0.0)
        cand = candidate(minimum_consumption=90000.0, donation_base_rate=1.0)
        basic = rules(cand)
        donation_first = replace(basic, candidate=replace(cand, priority="donation_first"))
        a = simulate((high,), Accounts(0, 0, 0),
                     Scenario(1, basic, RATES, 1.0, DonationPolicy("taxable_base", {})))[0].households[0]
        b = simulate((high,), Accounts(0, 0, 0),
                     Scenario(1, donation_first, RATES, 1.0, DonationPolicy("taxable_base", {})))[0].households[0]
        # basic_first protects the minimum consumption; donation_first gives more.
        self.assertLess(a.donation, b.donation)
        for row in (a, b):
            cash = row.opening_savings + row.income - row.tax + row.medical + row.charity
            self.assertGreaterEqual(row.household.savings, 0.0)
            self.assertLessEqual(row.consumption + row.donation, cash + 1e-6)
            # No double use of the same savings: end savings = cash - consumption - donation
            self.assertAlmostEqual(
                row.household.savings,
                cash - row.consumption - row.donation, places=8)

    def test_p11_02_split_tax_cross_bracket_donation(self):
        high = HouseholdAgent("high", "high", 1, 1.0, 300000.0, 0.0, 100000.0, 0.0)
        cand = candidate(capital_tax_rate=0.20, donation_base_rate=0.05)
        result = simulate((high,), Accounts(0, 0, 0),
                          Scenario(1, rules(cand, tax_base="labor_capital"), RATES, 1.0,
                                   DonationPolicy("taxable_base", {})))
        row = result[0].households[0]
        # high group has zero initial debt by the confirmed rule:
        # property 2% x 100k = 2,000; capital 20% = 400.
        self.assertAlmostEqual(row.property_income, 2000.0, places=8)
        self.assertAlmostEqual(row.capital_tax, 400.0, places=8)
        self.assertAlmostEqual(row.pre_base, 240000.0, places=8)
        self.assertAlmostEqual(row.donation, 12000.0, places=8)
        expected = oracle_tax(228000.0) + 400.0
        self.assertAlmostEqual(row.tax, expected, places=8)
        self.assertAlmostEqual(row.tax_saving,
                               oracle_tax(240000.0) - oracle_tax(228000.0), places=8)

    def test_p11_03_long_run_sector_conservation(self):
        h = sample()
        initial_savings = sum(x.weight * x.savings for x in h)
        initial_accounts = 1000.0 + 2000.0 + 3000.0
        cand = candidate(minimum_consumption=10000.0)
        path = simulate(h, Accounts(1000.0, 2000.0, 3000.0),
                        Scenario(20, rules(cand, charity="cash_equal_low"),
                                 RATES, 1.0, DonationPolicy("constant_amount", {"amount": 500.0})))
        prev = Accounts(1000.0, 2000.0, 3000.0)
        expected_total = initial_savings + initial_accounts
        for annual in path:
            rows = annual.households
            tax_total = sum(r.household.weight * r.tax for r in rows)
            don_total = sum(r.household.weight * r.donation for r in rows)
            med_paid = sum(r.household.weight * r.medical for r in rows)
            char_paid = sum(r.household.weight * r.charity for r in rows)
            self.assertAlmostEqual(annual.accounts.government,
                                   prev.government + 0.9 * tax_total, places=7)
            self.assertAlmostEqual(annual.accounts.medical,
                                   prev.medical + 0.1 * tax_total - med_paid, places=7)
            self.assertAlmostEqual(annual.accounts.charity,
                                   prev.charity + don_total - char_paid, places=7)
            cash_change = sum(
                r.household.weight * (r.household.savings - r.opening_savings)
                for r in rows)
            flow_change = sum(
                r.household.weight * (r.income - r.tax - r.donation
                                      + r.medical + r.charity - r.consumption)
                for r in rows)
            self.assertAlmostEqual(cash_change, flow_change, places=7)
            total_assets = (sum(r.household.weight * r.household.savings for r in rows)
                            + annual.accounts.government + annual.accounts.medical
                            + annual.accounts.charity)
            expected_total = (expected_total
                              + sum(r.household.weight * r.income for r in rows)
                              - sum(r.household.weight * r.consumption for r in rows))
            self.assertAlmostEqual(total_assets, expected_total, places=7)
            prev = annual.accounts
            self.assertGreaterEqual(annual.accounts.medical, 0.0)
            self.assertGreaterEqual(annual.accounts.government, 0.0)
            self.assertGreaterEqual(annual.accounts.charity, 0.0)

    def test_p11_04_archive_restore_candidate(self):
        # Build directly to avoid depending on the target checkout layout.
        h, a = sample(), Accounts(0, 0, 0)
        cand = candidate(minimum_consumption=10000.0)
        base = Scenario(2, rules(cand, charity="cash_equal_low"), RATES, 1.0,
                        DonationPolicy("constant_amount", {"amount": 500.0}))
        record = capture_experiment(
            experiment_id="p11", name="p11", baseline=base, households=h,
            accounts=a, intervention_year=1, seed=42, model_version="unknown")
        self.assertEqual(record.model_version, "phase4.2")
        with tempfile.TemporaryDirectory() as directory:
            path = save_experiment(record, Path(directory) / "exp.json")
            loaded = load_experiment(path)
            self.assertEqual(loaded.rerun(h, a), simulate(h, a, base))
            self.assertEqual(loaded.model_version, "phase4.2")

    def test_p11_05_cache_isolation(self):
        from fastapi.testclient import TestClient
        from backend.api import app
        client = TestClient(app)
        example = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        example.update(years=3, intervention_year=1)
        def post(level, cache=True, **changes):
            payload = json.loads(json.dumps(example))
            payload.update(changes)
            payload["output_level"] = level
            payload["cache"] = cache
            response = client.post("/api/compare", json=payload)
            self.assertEqual(response.status_code, 200, response.text[:300])
            return response.json()
        summary = post("summary")
        full = post("full")
        self.assertEqual(summary["cache"], "miss")
        self.assertEqual(full["cache"], "hit")  # baseline reused, response isolated
        self.assertNotIn("charts", summary["baseline"][0])
        self.assertIn("charts", full["baseline"][0])
        changed_payload = json.loads(json.dumps(example))
        changed_payload["baseline"]["candidate"]["capital_tax_rate"] = 0.10
        changed_payload["output_level"] = "summary"
        changed_payload["cache"] = True
        changed = client.post("/api/compare", json=changed_payload).json()
        changed["cache"] = changed.get("cache")
        self.assertEqual(changed["cache"], "miss")
        legacy = post("summary", cache=True)
        # candidate removed -> a different baseline key; must not hit candidate cache
        legacy_payload = json.loads(json.dumps(example))
        legacy_payload["baseline"].pop("candidate")
        legacy_payload["baseline"]["wealth_basis"] = "net"
        legacy_payload["baseline"]["tax_base"] = "primary_income"
        legacy_payload["baseline"]["donation_yuan"] = 500
        legacy_payload["output_level"] = "summary"
        legacy_payload["cache"] = True
        response = client.post("/api/compare", json=legacy_payload)
        self.assertEqual(response.status_code, 200, response.text[:300])
        self.assertEqual(response.json()["cache"], "miss")

    def test_p11_06_parameter_status_isolation(self):
        from fastapi.testclient import TestClient
        from backend.api import app
        meta = TestClient(app).get("/api/parameters").json()
        items = {x["key"]: x for x in meta["parameters"]}
        for key in ("baseline.candidate.exemption", "baseline.candidate.capital_tax_rate",
                    "baseline.candidate.allow_savings_drawdown",
                    "baseline.candidate.donation_base_rate"):
            item = items[key]
            self.assertIsNone(item.get("defaultValue"), key)
            self.assertIn("recommended", item, key)
            self.assertNotEqual(item.get("confirmationStatus"), "CONFIRMED_BY_TEACHER", key)
            self.assertNotEqual(item.get("ruleStatus"), "CONFIRMED_BY_TEACHER", key)
        minimum = items["baseline.candidate.minimum_consumption"]
        self.assertIsNone(minimum.get("defaultValue"))
        self.assertNotIn("recommended", minimum)
        self.assertIn(minimum.get("confirmationStatus"), ("TBD", "TEAM_PROPOSAL"))

    def test_p11_07_summary_full_contract(self):
        from fastapi.testclient import TestClient
        from backend.api import app
        example = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        example.update(years=3, intervention_year=1)
        client = TestClient(app)
        def get(level):
            r = client.post("/api/compare", json=dict(example, output_level=level))
            self.assertEqual(r.status_code, 200, r.text[:300])
            return r.json()
        s, f = get("summary"), get("full")
        self.assertEqual(s["units"], f["units"])
        self.assertEqual(s["capabilities"], f["capabilities"])
        for name in ("baseline", "intervention"):
            self.assertEqual(len(s[name]), 4)
            self.assertEqual(s[name][0]["year"], 0)
            for ys, yf in zip(s[name], f[name]):
                for key in ("totalAssets", "totalNetWealthWan", "totalHouseholds",
                            "totalIncome", "tax", "donation", "medicalTransfer",
                            "charityTransfer", "savings"):
                    self.assertEqual(ys[key], yf[key], (name, ys["year"], key))
                if "behavior" in ys and "behavior" in yf:
                    self.assertEqual(ys["behavior"], yf["behavior"],
                                     (name, ys["year"], "behavior"))
                for gs, gf in zip(ys["groups"], yf["groups"]):
                    for key in ("code", "incomeTotal", "taxPaid", "taxableIncome",
                                "propertyIncome", "effectiveTaxRate"):
                        self.assertEqual(gs[key], gf[key], (name, ys["year"], key))
        self.assertIn("behavior", s["baseline"][1])
        self.assertIn("targetConsumption", s["baseline"][1]["behavior"])
        self.assertNotIn("charts", s["baseline"][1])
        self.assertIn("charts", f["baseline"][1])

    def test_p11_08_wealth_basis_requires_candidate(self):
        from fastapi.testclient import TestClient
        from backend.api import app
        example = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        example.update(years=2, intervention_year=1)
        client = TestClient(app)
        no_candidate = json.loads(json.dumps(example))
        no_candidate["baseline"].pop("candidate")
        no_candidate["baseline"]["donation_yuan"] = 500
        no_candidate["baseline"]["tax_base"] = "primary_income"
        no_candidate["baseline"]["wealth_basis"] = "net_wealth"
        r = client.post("/api/compare", json=no_candidate)
        self.assertEqual(r.status_code, 422, r.text[:300])
        legacy = json.loads(json.dumps(no_candidate))
        legacy["baseline"]["wealth_basis"] = "net"
        r = client.post("/api/compare", json=legacy)
        self.assertEqual(r.status_code, 200, r.text[:300])


if __name__ == "__main__":
    unittest.main(verbosity=2)
