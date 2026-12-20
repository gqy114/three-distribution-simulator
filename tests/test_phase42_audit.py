"""Independent Phase 4.2 audit probes (feature-detected).

Targets Phase 4.2 `backend.candidate`/`CandidateRules`. On main or PR #9
11db25a the module is skipped explicitly; on Phase 4.2 it must run. Expected
values come from hand-written formulas in this file, not from production code.
"""

import math
import unittest
from dataclasses import replace

try:
    from backend.candidate import Candidate, consume, property_income
    from backend.experiment_store import DonationPolicy
    from backend.simulation import (
        Accounts,
        CandidateRules,
        HouseholdAgent,
        Scenario,
        simulate,
        tax_thresholds_for,
    )
    HAS_PHASE42 = True
except Exception:
    HAS_PHASE42 = False

RATES = (0.05, 0.10, 0.20, 0.30, 0.35)
THRESHOLDS = (36000.0, 144000.0, 300000.0, 420000.0)


def oracle_tax(base, thresholds=THRESHOLDS, rates=RATES):
    if base <= 0:
        return 0.0
    total = 0.0
    lower = 0.0
    for index, rate in enumerate(rates):
        upper = base if index == len(rates) - 1 else min(base, thresholds[index])
        if upper > lower:
            total += rate * (upper - lower)
        if index < len(rates) - 1:
            lower = thresholds[index]
    return total


def make_candidate(**overrides):
    data = dict(
        exemption=60000.0,
        exemption_unit="household_year",
        exemption_growth=0.0,
        capital_tax_rate=0.20,
        minimum_consumption=0.0,
        allow_savings_drawdown=True,
        priority="basic_first",
        deduction_basis="labor",
        tax_growth=0.0,
        donation_base_rate=None,
    )
    data.update(overrides)
    return Candidate(**data)


def make_rules(candidate=None, **overrides):
    candidate = candidate or make_candidate()
    data = dict(
        thresholds=THRESHOLDS,
        wealth_basis="net_wealth",
        debt_half_width=0.0,
        tax_base="labor_capital",
        deduction="same_year_no_carry",
        tax_schedule="five_bracket",
        medical_standard=1500.0,
        medical_scope="low",
        medical_surplus="carry",
        charity="reserve",
        spending_fraction=0.6,
        donation_funding="liquid_before_deduction",
        candidate=candidate,
    )
    data.update(overrides)
    return CandidateRules(**data)


def sample():
    return (
        HouseholdAgent("low", "low", 1, 1.0, 50000.0, 0.0, 10000.0, 0.0),
        HouseholdAgent("mid", "mid", 1, 1.0, 120000.0, 20000.0, 80000.0, 0.0),
        HouseholdAgent("high", "high", 1, 1.0, 250000.0, 50000.0, 100000.0, 0.0),
    )


def donation(amount=0.0):
    return DonationPolicy("constant_amount", {"amount": amount})


@unittest.skipUnless(HAS_PHASE42, "Phase 4.2 backend.candidate not present (main/11db25a)")
class Phase42AuditTests(unittest.TestCase):
    def test_p42_01_net_wealth_return_non_negative(self):
        # P42-01: net wealth basis truncates at zero; legacy "net" does not.
        self.assertEqual(property_income(0.0, 0.0, 1000.0, "net_wealth"), 0.0)
        self.assertEqual(property_income(0.0, 0.0, 1000.0, "net"), -20.0)
        self.assertEqual(property_income(1000.0, 0.0, 0.0, "net_wealth"), 20.0)
        self.assertEqual(property_income(1000.0, 2000.0, 0.0, "assets"), 60.0)
        self.assertEqual(property_income(1000.0, 2000.0, 0.0, "fixed_assets"), 40.0)

    def test_p42_02_labour_exemption(self):
        # P42-02: 60,000 per household; below pays no labour tax, above pays on excess.
        low = HouseholdAgent("low", "low", 1, 1.0, 50000.0, 0.0, 0.0, 0.0)
        mid = HouseholdAgent("mid", "mid", 1, 1.0, 70000.0, 0.0, 0.0, 0.0)
        rules = make_rules(make_candidate(capital_tax_rate=0.0),
                           tax_base="labor_only", wealth_basis="assets")
        result = simulate((low, mid), Accounts(0, 0, 0),
                          Scenario(1, rules, RATES, 0.0, donation(0.0)))
        self.assertEqual(result[0].households[0].tax, 0.0)
        self.assertAlmostEqual(result[0].households[1].pre_base, 10000.0)
        self.assertAlmostEqual(result[0].households[1].tax, 500.0, places=9)

    def test_p42_03_five_brackets_and_brackets(self):
        # P42-03: marginal continuity at each knot vs independent oracle.
        rules = make_rules(make_candidate(capital_tax_rate=0.0),
                           tax_base="labor_only", wealth_basis="assets")
        for labour in (60000.0, 96000.0, 204000.0, 360000.0, 480000.0):
            household = HouseholdAgent("h", "high", 1, 1.0, labour, 0.0, 0.0, 0.0)
            result = simulate((household,), Accounts(0, 0, 0),
                              Scenario(1, rules, RATES, 0.0, donation(0.0)))
            row = result[0].households[0]
            expected = oracle_tax(max(0.0, labour - 60000.0))
            self.assertAlmostEqual(row.tax, expected, places=8)
            self.assertAlmostEqual(row.pre_base, max(0.0, labour - 60000.0), places=8)

    def test_p42_04_capital_tax_is_separate(self):
        # P42-04: capital tax = 20% of property income, labour taxed separately.
        household = HouseholdAgent("mid", "mid", 1, 1.0, 100000.0, 0.0, 100000.0, 0.0)
        rules = make_rules()
        result = simulate((household,), Accounts(0, 0, 0),
                          Scenario(1, rules, RATES, 0.0, donation(0.0)))
        row = result[0].households[0]
        # debt = 30% of 100,000 = 30,000; net wealth = 100,000 - 30,000 = 70,000
        self.assertAlmostEqual(row.property_income, 1400.0, places=8)
        self.assertAlmostEqual(row.capital_tax, 280.0, places=8)
        self.assertAlmostEqual(row.pre_base, 40000.0, places=8)
        expected = oracle_tax(40000.0) + 280.0
        self.assertAlmostEqual(row.tax, expected, places=8)

    def test_p42_05_donation_across_brackets(self):
        # P42-05: donation deduction saving = T(pre) - T(pre - donation).
        household = HouseholdAgent("high", "high", 1, 1.0, 300000.0, 100000.0, 0.0, 0.0)
        rules = make_rules(make_candidate(
            capital_tax_rate=0.0, donation_base_rate=0.05),
            tax_base="labor_only", wealth_basis="assets", charity="cash_equal_low")
        result = simulate((household,), Accounts(0, 0, 0),
                          Scenario(1, rules, RATES, 1.0,
                                   DonationPolicy("taxable_base", {})))
        row = result[0].households[0]
        pre = 240000.0
        gift = 12000.0
        self.assertAlmostEqual(row.pre_base, pre, places=8)
        self.assertAlmostEqual(row.donation, gift, places=8)
        self.assertAlmostEqual(row.tax_saving,
                               oracle_tax(pre) - oracle_tax(pre - gift), places=8)

    def test_p42_06_tax_indexation(self):
        # P42-06: tax_growth raises thresholds; same labour pays less tax by year 3.
        household = HouseholdAgent("mid", "mid", 1, 1.0, 100000.0, 0.0, 0.0, 0.0)
        fixed = make_rules(make_candidate(capital_tax_rate=0.0, tax_growth=0.0),
                           tax_base="labor_only", wealth_basis="assets")
        grown = make_rules(make_candidate(capital_tax_rate=0.0, tax_growth=0.05),
                           tax_base="labor_only", wealth_basis="assets")
        a = simulate((household,), Accounts(0, 0, 0),
                     Scenario(1, fixed, RATES, 0.0, donation(0.0)))[0].households[0].tax
        b = simulate((household,), Accounts(0, 0, 0),
                     Scenario(1, grown, RATES, 0.0, donation(0.0)))[0].households[0].tax
        self.assertEqual(a, b)  # year 1 base thresholds identical
        scenario_fixed = Scenario(3, fixed, RATES, 0.0, donation(0.0))
        scenario_grown = Scenario(3, grown, RATES, 0.0, donation(0.0))
        self.assertGreater(tax_thresholds_for(scenario_grown, 3)[0],
                           tax_thresholds_for(scenario_fixed, 3)[0])
        # Year 3: labour grows 5% annually; higher thresholds reduce tax.
        path_fixed = simulate((household,), Accounts(0, 0, 0), scenario_fixed)
        path_grown = simulate((household,), Accounts(0, 0, 0), scenario_grown)
        self.assertGreater(path_fixed[-1].households[0].tax,
                           path_grown[-1].households[0].tax)

    def test_p42_07_minimum_consumption_and_drawdown(self):
        # P42-07: target=max(min, rate*resources); drawdown limited by cash.
        household = HouseholdAgent("low", "low", 1, 1.0, 20000.0, 50000.0, 0.0, 0.0)
        rules = make_rules(make_candidate(
            capital_tax_rate=0.0, minimum_consumption=30000.0,
            allow_savings_drawdown=True), tax_base="labor_only",
            wealth_basis="assets", spending_fraction=0.1, charity="reserve")
        result = simulate((household,), Accounts(0, 0, 0),
                          Scenario(1, rules, RATES, 0.0, donation(0.0)))
        row = result[0].households[0]
        self.assertAlmostEqual(row.target, 30000.0, places=8)
        self.assertAlmostEqual(row.income, 21000.0, places=8)  # 20,000 labour + 1,000 property
        self.assertAlmostEqual(row.consumption, 30000.0, places=8)
        self.assertAlmostEqual(row.drawdown, 9000.0, places=8)
        self.assertAlmostEqual(row.household.savings, 41000.0, places=8)

    def test_p42_08_savings_exhausted_stops(self):
        # P42-08: with insufficient cash, consumption stops at cash; no negative savings.
        household = HouseholdAgent("low", "low", 1, 1.0, 20000.0, 5000.0, 0.0, 0.0)
        rules = make_rules(make_candidate(
            capital_tax_rate=0.0, minimum_consumption=30000.0,
            allow_savings_drawdown=True), tax_base="labor_only",
            wealth_basis="assets", spending_fraction=0.1, charity="reserve")
        result = simulate((household,), Accounts(0, 0, 0),
                          Scenario(1, rules, RATES, 0.0, donation(0.0)))
        row = result[0].households[0]
        self.assertAlmostEqual(row.income, 20100.0, places=8)  # 20,000 + 100 property
        self.assertAlmostEqual(row.consumption, 25100.0, places=8)
        self.assertAlmostEqual(row.household.savings, 0.0, places=8)
        self.assertGreaterEqual(row.household.savings, 0.0)

    def test_p42_09_social_security_carry_and_shortfall(self):
        # P42-09: budget = opening + 10% tax; pay min(budget, 1500*recipients).
        mid = HouseholdAgent("mid", "mid", 1, 1.0, 100000.0, 0.0, 0.0, 0.0)
        low = HouseholdAgent("low", "low", 1, 1.0, 20000.0, 0.0, 0.0, 0.0)
        rules = make_rules(make_candidate(capital_tax_rate=0.0),
                           tax_base="labor_only", wealth_basis="assets")
        result = simulate((mid, low), Accounts(0, 0, 0),
                          Scenario(2, rules, RATES, 0.0, donation(0.0)))
        first, second = result
        tax_mid = oracle_tax(40000.0)
        budget1 = 0.10 * tax_mid
        expected_pay1 = min(budget1, 1500.0)
        self.assertAlmostEqual(first.households[1].medical, expected_pay1, places=8)
        self.assertAlmostEqual(first.accounts.medical, budget1 - expected_pay1, places=8)
        # year 2: opening balance carries; payment again min(balance+10% tax, 1500)
        balance = first.accounts.medical
        # year 2 labour 105,000 -> pre 45,000 -> tax 2,700; budget 270
        budget2 = balance + 0.10 * oracle_tax(45000.0)
        self.assertAlmostEqual(second.households[1].medical,
                               min(budget2, 1500.0), places=8)
        self.assertAlmostEqual(second.accounts.medical,
                               budget2 - min(budget2, 1500.0), places=8)

    def test_p42_10_charity_flow_and_conservation(self):
        # P42-10: donations enter charity account and are paid to low-income only.
        high = HouseholdAgent("high", "high", 1, 1.0, 300000.0, 100000.0, 0.0, 0.0)
        low = HouseholdAgent("low", "low", 1, 1.0, 20000.0, 0.0, 0.0, 0.0)
        rules = make_rules(make_candidate(capital_tax_rate=0.0,
                                          donation_base_rate=0.05),
                           tax_base="labor_only", wealth_basis="assets",
                           charity="cash_equal_low")
        result = simulate((high, low), Accounts(0, 0, 0),
                          Scenario(1, rules, RATES, 1.0,
                                   DonationPolicy("taxable_base", {})))
        row_high, row_low = result[0].households
        gift = 12000.0
        self.assertAlmostEqual(row_high.donation, gift, places=8)
        self.assertAlmostEqual(row_low.charity, gift, places=8)
        self.assertAlmostEqual(result[0].accounts.charity, 0.0, places=8)
        # No double counting: low's charity is a transfer, not income.
        self.assertAlmostEqual(row_low.income, 20000.0, places=8)

    def test_p42_11_priority_protects_basic_consumption(self):
        # P42-11: basic_first reserves minimum consumption from donation capacity.
        high = HouseholdAgent("high", "high", 1, 1.0, 100000.0, 5000.0, 0.0, 0.0)
        rules_basic = make_rules(make_candidate(
            capital_tax_rate=0.0, minimum_consumption=100000.0,
            donation_base_rate=0.50, priority="basic_first", allow_savings_drawdown=True),
            tax_base="labor_only", wealth_basis="assets")
        rules_donation = replace(rules_basic, candidate=replace(
            rules_basic.candidate, priority="donation_first"))
        a = simulate((high,), Accounts(0, 0, 0),
                     Scenario(1, rules_basic, RATES, 1.0, DonationPolicy("taxable_base", {})))[0].households[0]
        b = simulate((high,), Accounts(0, 0, 0),
                     Scenario(1, rules_donation, RATES, 1.0, DonationPolicy("taxable_base", {})))[0].households[0]
        self.assertLess(a.donation, b.donation)
        self.assertGreaterEqual(a.household.savings, 0.0)
        self.assertGreaterEqual(a.consumption, 0.0)

    def test_p42_12_long_run_invariants(self):
        # P42-12: 50 years finite, non-negative savings, non-negative accounts.
        rules = make_rules(make_candidate(minimum_consumption=10000.0))
        result = simulate(sample(), Accounts(1000.0, 2000.0, 3000.0),
                          Scenario(50, rules, RATES, 1.0, donation(0.0)))
        self.assertEqual(len(result), 50)
        for annual in result:
            self.assertTrue(math.isfinite(annual.balance_error))
            for row in annual.households:
                self.assertTrue(all(math.isfinite(x) for x in (
                    row.income, row.tax, row.donation, row.consumption,
                    row.household.savings)), row.household.id)
                self.assertGreaterEqual(row.household.savings, 0.0)
            self.assertGreaterEqual(annual.accounts.medical, 0.0)
            self.assertGreaterEqual(annual.accounts.government, 0.0)
            self.assertGreaterEqual(annual.accounts.charity, 0.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
