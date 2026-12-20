"""PR #11 focused P1/P2 review probes (feature-detected).

P1: savings competition, split labour/capital tax + cross-bracket donation,
    long-run sector conservation.
P2: archive restore, cache isolation, parameter status isolation,
    summary/full contract, independent wealth-basis contract.

Expected values are hand-written in this file; no production formula is used
as the oracle. On main/PR #9 the whole class skips explicitly. P11-02's
version-aware test runs the old 422 contract on 7183195 and the independent
200 contract on PR #11 4db35e5; the isolation test only runs on the latter.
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
    from backend.candidate import Candidate, property_income
    from backend.experiment_store import (
        DonationPolicy, capture_experiment, load_experiment, save_experiment,
    )
    from backend.parameters import PARAMETERS
    from backend.simulation import (
        Accounts, CandidateRules, HouseholdAgent, Rules, Scenario, simulate,
    )
    HAS = True
except Exception:
    HAS = False

# P11-02 was fixed in PR #11 4db35e5: wealth_basis no longer requires a
# candidate.  Detect the contract from the declared metadata rather than from
# the endpoint under test, so a new-contract regression cannot silently take
# the old-version branch.
NEW_WEALTH_BASIS = False
if HAS:
    _wealth_item = next(
        (item for item in PARAMETERS if item.get("key") == "baseline.wealth_basis"),
        None,
    )
    NEW_WEALTH_BASIS = bool(
        _wealth_item is not None
        and _wealth_item.get("requiresCandidate") is False
    )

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


WEALTH_GROUPS = ("low", "lower_mid", "mid", "upper_mid", "high")


def wealth_sample():
    """Five unit-weight households; middle three carry 30% of fixed assets."""
    return tuple(
        HouseholdAgent(str(i), group, 1, 1.0, 100000.0, 10000.0, 20000.0, 0.0)
        for i, group in enumerate(WEALTH_GROUPS)
    )


def wealth_body(basis="net_wealth"):
    """No-candidate comparison request with donation disabled."""
    return {
        "years": 2,
        "seed": 42,
        "households": [
            {
                "id": str(i),
                "group": group,
                "people": 1,
                "weight": 1.0,
                "labor0": 100000.0,
                "savings": 10000.0,
                "fixed_assets": 20000.0,
                "epsilon": 0.0,
            }
            for i, group in enumerate(WEALTH_GROUPS)
        ],
        "accounts": {"medical": 0.0, "government": 0.0, "charity": 0.0},
        "baseline": {
            "thresholds": list(THRESHOLDS),
            "wealth_basis": basis,
            "debt_half_width": 0.1,
            "tax_base": "primary_income",
            "deduction": "same_year_no_carry",
            "tax_schedule": "five_bracket",
            "medical_standard": 1500.0,
            "medical_scope": "low",
            "medical_surplus": "carry",
            "charity": "reserve",
            "spending_fraction": 0.6,
            "donation_funding": "liquid_before_deduction",
            "rates": list(RATES),
            "intensity": 1.0,
            "donation_yuan": 0.0,
        },
        "grouping": {
            "mode": "fixed_initial",
            "income_measure": "annual_income",
            "update_timing": "each_snapshot",
        },
        "policy": {"intensity": 2.0},
        "intervention_year": 1,
        "output_level": "summary",
        "cache": False,
    }


def expected_property(basis, group):
    """Independent 2% property-income formula for the wealth fixture."""
    debt = 6000.0 if group in ("lower_mid", "mid", "upper_mid") else 0.0
    if basis == "net_wealth":
        return 0.02 * max(0.0, 30000.0 - debt)
    if basis == "net":
        return 0.02 * (30000.0 - debt)
    if basis in ("assets", "gross_assets"):
        return 0.02 * 30000.0
    if basis == "fixed_assets":
        return 0.02 * 20000.0
    raise AssertionError("unknown basis " + basis)


def expected_tax(basis):
    return sum(
        oracle_tax(100000.0 + expected_property(basis, group))
        for group in WEALTH_GROUPS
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
        post("summary", cache=True)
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

    def test_p11_08_wealth_basis_contract(self):
        """P11-02: basis is independent from candidate on the new contract.

        On 7183195 the same request is still rejected: that historical
        behaviour remains asserted separately so a new-contract regression
        cannot be mistaken for the old contract.
        """
        from fastapi.testclient import TestClient
        from backend.api import app

        client = TestClient(app)
        new_bases = ("net_wealth", "gross_assets", "fixed_assets")
        old_bases = ("net", "assets")
        if NEW_WEALTH_BASIS:
            for basis in new_bases + old_bases:
                r = client.post("/api/compare", json=wealth_body(basis))
                self.assertEqual(r.status_code, 200, (basis, r.text[:300]))
                payload = r.json()
                self.assertEqual(payload["metadata"]["wealthBasis"], basis)
                self.assertEqual(
                    bool(payload["metadata"].get("warnings")), basis == "net",
                    (basis, payload["metadata"].get("warnings")),
                )
                self.assertEqual(payload["metadata"]["ruleSet"], "legacy")
                frame = payload["baseline"][1]
                self.assertFalse(frame["behaviorAvailable"], basis)
                self.assertNotIn("behavior", frame, basis)
                observed = [g["propertyIncome"]["value"] for g in frame["groups"]]
                expected = [expected_property(basis, g) for g in WEALTH_GROUPS]
                for got, want in zip(observed, expected):
                    self.assertAlmostEqual(got, want, places=8, msg=(basis, observed, expected))
                self.assertAlmostEqual(
                    frame["tax"]["value"], expected_tax(basis), places=8,
                    msg=(basis, frame["tax"]["value"], expected_tax(basis)),
                )
                # No candidate-only fields leak into the frame/group payload.
                for group in frame["groups"]:
                    self.assertNotIn("behavior", group, basis)
                    self.assertNotIn("targetConsumption", group, basis)
                    self.assertNotIn("capitalTax", group, basis)
        else:
            for basis in new_bases:
                r = client.post("/api/compare", json=wealth_body(basis))
                self.assertEqual(r.status_code, 422, (basis, r.text[:300]))
            for basis in old_bases:
                r = client.post("/api/compare", json=wealth_body(basis))
                self.assertEqual(r.status_code, 200, (basis, r.text[:300]))
                frame = r.json()["baseline"][1]
                observed = [g["propertyIncome"]["value"] for g in frame["groups"]]
                expected = [expected_property(basis, g) for g in WEALTH_GROUPS]
                for got, want in zip(observed, expected):
                    self.assertAlmostEqual(got, want, places=8, msg=(basis, observed, expected))

        bad = wealth_body("net_wealth")
        bad["baseline"]["wealth_basis"] = "bad"
        self.assertEqual(client.post("/api/compare", json=bad).status_code, 422)

        # Function-level negative net wealth: net stays signed; net_wealth truncates.
        self.assertEqual(property_income(0.0, 0.0, 100.0, "net"), -2.0)
        self.assertEqual(property_income(0.0, 0.0, 100.0, "net_wealth"), 0.0)

    @unittest.skipUnless(
        NEW_WEALTH_BASIS, "independent wealth basis contract not present")
    def test_p11_09_no_candidate_mechanics(self):
        """P11-02 isolation: no candidate, split tax, floor or drawdown."""
        households = wealth_sample()
        for basis in ("net_wealth", "net", "assets", "gross_assets", "fixed_assets"):
            rules = Rules(
                thresholds=THRESHOLDS,
                wealth_basis=basis,
                debt_half_width=0.1,
                tax_base="primary_income",
                deduction="same_year_no_carry",
                tax_schedule="five_bracket",
                medical_standard=1500.0,
                medical_scope="low",
                medical_surplus="carry",
                charity="reserve",
                spending_fraction=0.6,
                donation_funding="liquid_before_deduction",
            )
            scenario = Scenario(
                1, rules, RATES, 1.0,
                DonationPolicy("constant_amount", {"amount": 0.0}),
            )
            rows = simulate(households, Accounts(0, 0, 0), scenario)[0].households
            for household, row in zip(households, rows, strict=True):
                self.assertEqual(type(row).__name__, "HouseholdYear", basis)
                self.assertFalse(hasattr(row, "target"), basis)
                self.assertFalse(hasattr(row, "capital_tax"), basis)
                self.assertFalse(hasattr(row, "drawdown"), basis)
                prop = expected_property(basis, household.group)
                self.assertAlmostEqual(row.income, 100000.0 + prop, places=8, msg=basis)
                self.assertAlmostEqual(
                    row.tax, oracle_tax(row.income), places=8,
                    msg=(basis, row.income, row.tax),
                )
                self.assertAlmostEqual(row.donation, 0.0, places=8)
                resources = row.income - row.tax + row.medical + row.charity
                self.assertAlmostEqual(
                    row.consumption, 0.6 * max(0.0, resources), places=8,
                    msg=(basis, row.consumption, resources),
                )
                self.assertAlmostEqual(
                    row.household.savings,
                    household.savings + resources - row.consumption, places=8,
                )
                self.assertGreaterEqual(row.household.savings, 0.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
