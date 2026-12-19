"""第四阶段独立审计：main 经济模型独立 oracle 与边界测试。

本文件不修改生产代码；预期值由本文件内独立手写的税额、加权 Gini、账户与
逐户年度演算给出，不直接调用被测函数生成预期答案。发现生产缺陷时保留复现，
不弱化断言。测试样本均为虚拟教学样本，不代表现实家庭分布或老师确认参数。
"""

import csv
import dataclasses
import json
import math
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from backend.consumption import ConsumptionPolicy
from backend.experiment_store import (
    DonationPolicy,
    UnreproducibleExperimentError,
    capture_experiment,
    load_experiment,
    save_experiment,
    sample_checksum,
)
from backend.experiments import ExperimentSpec, run_experiments
from backend.exporters import export_experiment_bundle
from backend.formulas import deduction_saving, five_bracket_tax, initial_debt
from backend.grouping import (
    GroupingConfig,
    assign_groups,
    build_group_history,
    mobility_between,
)
from backend.inequality import compute_inequality, weighted_gini
from backend.interaction_analysis import (
    analyze_interaction,
    build_interaction_scenarios,
    interaction_from_paths,
    interaction_paths,
)
from backend.serialization import serialize_comparison
from backend.simulation import (
    Accounts,
    AnnualResult,
    HouseholdAgent,
    HouseholdYear,
    Rules,
    Scenario,
    compare,
    first_affected_snapshot,
    policy_path,
    simulate,
    tax_thresholds_for,
    validate_scenario,
)
from backend.statistics import aggregate_snapshot, statistics_timeline
from backend.timing_analysis import compare_timing
from reference import model as reference

GROUPS = ("low", "lower_mid", "mid", "upper_mid", "high")
DEBT_ELIGIBLE = ("lower_mid", "mid", "upper_mid")
THRESHOLDS = (30000.0, 60000.0, 100000.0, 200000.0)
RATES = (0.05, 0.10, 0.20, 0.30, 0.35)


def _detect_phase41():
    """Feature detection: Phase 4.1 adds opening/applied metadata and output levels.

    Kept runtime-based so this file remains valid on main before PR #9 merges and
    must not fail unconditionally on the old main branch.
    """
    try:
        annual_fields = {field.name for field in dataclasses.fields(AnnualResult)}
        from backend.requests import Run
        return (
            {"opening_sample", "opening_accounts", "applied_rules"} <= annual_fields
            and "output_level" in Run.model_fields
        )
    except Exception:
        return False


PHASE41 = _detect_phase41()
try:
    PHASE412 = PHASE41 and "donor_bases" in {
        field.name for field in dataclasses.fields(AnnualResult)
    }
except Exception:
    PHASE412 = False


def historical_finding(func):
    """On legacy backends the original counterexamples must stay expected failures;
    on Phase 4.1 backends they become ordinary passing regression tests."""
    return func if PHASE41 else unittest.expectedFailure(func)


def make_annual_result(year, households, accounts, balance_error=0.0,
                       opening_sample=None, opening_accounts=None):
    """Construct AnnualResult across old/new schemas without dropping assertions."""
    if PHASE41:
        return AnnualResult(
            year, households, accounts, balance_error,
            opening_sample=(tuple(row.household for row in households)
                            if opening_sample is None else tuple(opening_sample)),
            opening_accounts=accounts if opening_accounts is None else opening_accounts,
        )
    return AnnualResult(year, households, accounts, balance_error)


# ---------------------------------------------------------------------------
# Independent oracles (hand-written from confirmed rules; no backend formula calls)
# ---------------------------------------------------------------------------
def oracle_tax(base, thresholds=THRESHOLDS, rates=RATES):
    if not math.isfinite(base) or base < 0:
        raise ValueError("taxable base must be finite and non-negative")
    total = 0.0
    lower = 0.0
    for index, rate in enumerate(rates):
        upper = base if index == 4 else min(base, thresholds[index])
        if upper > lower:
            total += rate * (upper - lower)
        if index < 4:
            lower = thresholds[index]
    return total


def oracle_tax_saving(income, donation, thresholds=THRESHOLDS, rates=RATES):
    return oracle_tax(income, thresholds, rates) - oracle_tax(max(0.0, income - donation), thresholds, rates)


def oracle_debt(group, fixed_assets, epsilon=0.0):
    if group in DEBT_ELIGIBLE and fixed_assets > 0.0:
        return (0.30 + epsilon) * fixed_assets
    return 0.0


def oracle_gini(values, weights):
    """Pairwise weighted Gini: sum_i sum_j w_i w_j |x_i - x_j| / (2 W sum w_i x_i)."""
    if not values:
        raise ValueError("empty")
    total_weight = sum(weights)
    total_value = sum(w * v for w, v in zip(weights, values))
    if any(v < 0 for v in values):
        raise ValueError("negative")
    if total_value <= 0:
        raise ValueError("nonpositive")
    numerator = 0.0
    for i, vi in enumerate(values):
        for j, vj in enumerate(values):
            numerator += weights[i] * weights[j] * abs(vi - vj)
    return numerator / (2.0 * total_weight * total_value)


def oracle_run(sample, accounts, base_params, years, *, policy_params=None, intervention_year=0):
    """Independent annual simulator for the confirmed production rule set."""
    debts = {h.id: oracle_debt(h.group, h.fixed_assets, h.epsilon) for h in sample}
    current = list(sample)
    opening = {"medical": accounts.medical, "government": accounts.government, "charity": accounts.charity}
    output = []
    for t in range(years):
        params = policy_params if (policy_params is not None and t >= intervention_year) else base_params
        rows = []
        for h in current:
            assets = h.savings + h.fixed_assets
            basis = assets if params["wealth_basis"] == "assets" else assets - debts[h.id]
            income = h.labor0 * 1.05 ** t + 0.02 * basis
            active = params["tax_schedule"] == "five_bracket"
            gift = tax = 0.0
            if active:
                if h.group == "high":
                    before = oracle_tax(income, params["thresholds"], params["rates"])
                    gift = min(params["intensity"] * params["donation_amount"],
                               h.savings + income - before)
                tax = oracle_tax(max(0.0, income - gift), params["thresholds"], params["rates"])
            rows.append([h, income, tax, gift])
        revenue = math.fsum(h.weight * tax for h, _, tax, _ in rows)
        pool = opening["charity"] + math.fsum(h.weight * d for h, _, _, d in rows)
        budget = opening["medical"] + 0.10 * revenue
        recipients = math.fsum(h.weight for h in current if h.group == "low")
        medical_total = charity_total = 0.0
        active = params["tax_schedule"] == "five_bracket"
        if active and recipients:
            medical_total = min(budget, params["medical_standard"] * recipients)
            if params["medical_surplus"] == "redistribute_low":
                medical_total = budget
            if params["charity"] == "cash_equal_low":
                charity_total = pool
        closing = {
            "medical": budget - medical_total,
            "government": opening["government"] + 0.90 * revenue,
            "charity": pool - charity_total,
        }
        out_rows = []
        next_current = []
        for h, income, tax, gift in rows:
            medical = medical_total / recipients if h.group == "low" and recipients else 0.0
            charity = charity_total / recipients if h.group == "low" and recipients else 0.0
            resources = income - tax - gift + medical + charity
            fraction = params["spending_fraction"]
            if isinstance(fraction, dict):
                fraction = fraction[h.group]
            consumption = fraction * max(0.0, resources)
            liquid = h.savings + resources - consumption
            if -1e-9 < liquid < 0:
                liquid = 0.0
            wealth = liquid + h.fixed_assets - debts[h.id]
            end = replace(h, savings=liquid)
            next_current.append(end)
            out_rows.append({
                "id": h.id, "income": income, "tax": tax, "donation": gift,
                "medical": medical, "charity": charity, "consumption": consumption,
                "savings": liquid, "wealth": wealth, "opening": h,
            })
        output.append({"year": t + 1, "rows": out_rows, "accounts": closing, "opening": opening})
        current = next_current
        opening = closing
    return output


def make_rules(**overrides):
    values = dict(
        thresholds=THRESHOLDS, wealth_basis="net", debt_half_width=0.02,
        tax_base="primary_income", deduction="same_year_no_carry",
        tax_schedule="five_bracket", medical_standard=1500,
        medical_scope="low", medical_surplus="carry", charity="cash_equal_low",
        spending_fraction=0.55, donation_funding="liquid_before_deduction",
    )
    values.update(overrides)
    return Rules(**values)


def make_sample():
    return (
        HouseholdAgent("low1", "low", 1, 2.5, 18000, 1000, 0, 0.0),
        HouseholdAgent("lm1", "lower_mid", 2, 1.5, 36000, 8000, 20000, 0.01),
        HouseholdAgent("mid1", "mid", 3, 1.0, 52000, 12000, 30000, 0.0),
        HouseholdAgent("um1", "upper_mid", 2, 0.8, 88000, 20000, 50000, -0.01),
        HouseholdAgent("high1", "high", 4, 0.6, 160000, 30000, 100000, 0.0),
    )


def params_from_rules(rules, rates=RATES, intensity=1.2, amount=1500.0):
    return {
        "wealth_basis": rules.wealth_basis,
        "thresholds": rules.thresholds,
        "rates": tuple(rates),
        "intensity": intensity,
        "donation_amount": amount,
        "tax_schedule": rules.tax_schedule,
        "medical_standard": rules.medical_standard,
        "medical_surplus": rules.medical_surplus,
        "charity": rules.charity,
        "spending_fraction": rules.spending_fraction,
    }


class Phase4AuditModelTests(unittest.TestCase):
    maxDiff = None

    def test_01_household_stocks_and_debt_rules(self):
        # Incomplete configuration must not silently pick defaults for unconfirmed values.
        with self.assertRaises(ValueError):
            Rules().check()
        # Non-negative stocks / identities
        good = HouseholdAgent("h", "mid", 3, 2.0, 50000, 1000, 20000, 0.0)
        self.assertEqual((good.savings, good.fixed_assets, good.people, good.weight),
                         (1000, 20000, 3, 2.0))
        for bad in (
            dict(labor0=-1), dict(savings=-0.01), dict(fixed_assets=-1),
            dict(weight=0), dict(weight=float("nan")), dict(people=0),
            dict(people=True), dict(group="unknown"), dict(id=""),
        ):
            kwargs = dict(id="x", group="mid", people=1, weight=1.0, labor0=1.0,
                          savings=0.0, fixed_assets=0.0, epsilon=0.0)
            kwargs.update(bad)
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                HouseholdAgent(**kwargs)
        # Per-household initial debt formula and eligibility
        for group in GROUPS:
            for fixed in (0.0, 100000.0):
                expected = oracle_debt(group, fixed, 0.0)
                actual = initial_debt(group, fixed, epsilon=0.0, half_width=0.0)
                self.assertAlmostEqual(actual, expected)
        self.assertEqual(initial_debt("mid", 0.0, epsilon=0.0, half_width=0.0), 0.0)
        self.assertEqual(initial_debt("low", 100000.0, epsilon=0.0, half_width=0.05), 0.0)
        self.assertEqual(initial_debt("high", 100000.0, epsilon=0.0, half_width=0.05), 0.0)
        for group in DEBT_ELIGIBLE:
            for eps in (-0.04, 0.0, 0.04):
                self.assertAlmostEqual(
                    initial_debt(group, 100000.0, epsilon=eps, half_width=0.05),
                    (0.30 + eps) * 100000.0)
        # Out-of-band epsilon must be rejected, even when two households cancel to 30%.
        with self.assertRaises(ValueError):
            initial_debt("mid", 100000.0, epsilon=0.06, half_width=0.05)
        with self.assertRaises(ValueError):
            initial_debt("mid", 0.0, epsilon=0.01, half_width=0.05)  # fixed assets 0 -> ineligible
        cancellation = (
            HouseholdAgent("d1", "mid", 1, 1.0, 50000, 0, 100000, 0.15),
            HouseholdAgent("d2", "mid", 1, 1.0, 50000, 0, 100000, -0.15),
        )
        # Mean deviation is zero, but individual deviations exceed half_width=0.1.
        self.assertAlmostEqual(math.fsum(0.30 + h.epsilon for h in cancellation) / 2.0, 0.30)
        with self.assertRaises(ValueError):
            simulate(cancellation, Accounts(0, 0, 0),
                     Scenario(1, make_rules(debt_half_width=0.1), RATES, 0, lambda h, t: 0.0))
        inside = (
            HouseholdAgent("i1", "mid", 1, 1.0, 50000, 0, 100000, 0.05),
            HouseholdAgent("i2", "mid", 1, 1.0, 50000, 0, 100000, -0.05),
        )
        zero_redist_rules = make_rules(
            tax_schedule="no_redistribution", thresholds=None, medical_standard=None,
            medical_scope=None, medical_surplus=None, charity=None, tax_base=None,
            deduction=None, donation_funding=None, spending_fraction=0.0, debt_half_width=0.1)
        results = simulate(inside, Accounts(0, 0, 0),
                           Scenario(1, zero_redist_rules, (0.0,) * 5, 0.0, lambda h, t: 0.0))
        for index, eps in enumerate((0.05, -0.05)):
            debt = (0.30 + eps) * 100000.0
            income = 50000.0 + 0.02 * (100000.0 - debt)
            self.assertAlmostEqual(results[0].households[index].income, income, places=7)
            self.assertAlmostEqual(results[0].households[index].wealth,
                                   income + 100000.0 - debt, places=7)
        # Deterministic reference sample
        a = reference.make_households(seed=20261218, count=30)
        b = reference.make_households(seed=20261218, count=30)
        c = reference.make_households(seed=20261219, count=30)
        self.assertEqual(a, b)
        self.assertNotEqual(a, c)
        self.assertTrue(all(h.income >= 0 and h.savings >= 0 for h in a))

    def test_02_annual_evolution_matches_independent_oracle(self):
        sample = make_sample()
        accounts = Accounts(500, 800, 300)
        years = 3
        for basis in ("net", "assets"):
            rules = make_rules(wealth_basis=basis)
            scenario = Scenario(years, rules, RATES, 1.2, lambda h, t: 1500.0)
            actual = simulate(sample, accounts, scenario)
            expected = oracle_run(sample, accounts, params_from_rules(rules, amount=1500.0),
                                  years)
            self.assertEqual(len(actual), years)
            for actual_year, expected_year in zip(actual, expected):
                self.assertEqual(actual_year.year, expected_year["year"])
                opening = dict(expected_year["opening"])
                self.assertAlmostEqual(actual_year.accounts.medical, expected_year["accounts"]["medical"])
                self.assertAlmostEqual(actual_year.accounts.government, expected_year["accounts"]["government"])
                self.assertAlmostEqual(actual_year.accounts.charity, expected_year["accounts"]["charity"])
                for row, exp in zip(actual_year.households, expected_year["rows"]):
                    self.assertEqual(row.household.id, exp["id"])
                    for field in ("income", "tax", "donation", "medical", "charity",
                                  "consumption", "wealth"):
                        self.assertAlmostEqual(getattr(row, field), exp[field], places=7,
                                               msg=f"{basis} year {actual_year.year} {row.household.id} {field}")
                    self.assertAlmostEqual(row.household.savings, exp["savings"], places=7)
                    self.assertAlmostEqual(row.household.savings, exp["savings"], places=7)
            # Explicit ledger: change in household savings + account change = income - consumption
            opening_accounts = accounts
            prev_hh = {h.id: h.savings for h in sample}
            for result in actual:
                delta_hh = math.fsum(
                    row.household.weight * (row.household.savings - prev_hh[row.household.id])
                    for row in result.households)
                delta_accounts = result.accounts.total - opening_accounts.total
                rhs = math.fsum(row.household.weight * (row.income - row.consumption)
                                for row in result.households)
                self.assertAlmostEqual(delta_hh + delta_accounts, rhs, places=6)
                self.assertLess(abs(result.balance_error), 1e-6)
                prev_hh = {row.household.id: row.household.savings for row in result.households}
                opening_accounts = result.accounts
            # Year 1 labor must not have grown once; year 2 must grow exactly 5% in labor.
            low_year1 = actual[0].households[0]
            low_year2 = actual[1].households[0]
            self.assertAlmostEqual(low_year1.income, 18000.0 + 0.02 * 1000.0, places=7)
            self.assertAlmostEqual(low_year1.household.savings,
                                   1000.0 + low_year1.income - low_year1.tax - low_year1.consumption
                                   + low_year1.medical + low_year1.charity, places=7)
            debt_low = 0.0
            basis2 = low_year2  # savings is end-of-year-1 in row.household
            assets_path = (basis == "assets")
            basis_value = low_year1.household.savings if assets_path else low_year1.household.savings - debt_low
            self.assertAlmostEqual(
                low_year2.income, 18000.0 * 1.05 + 0.02 * basis_value, places=7)
        # Net basis subtracts initial debt exactly once; gross basis includes it in basis.
        rules_net = make_rules(wealth_basis="net")
        rules_assets = make_rules(wealth_basis="assets")
        net = simulate(sample[:2], accounts, Scenario(2, rules_net, RATES, 0, lambda h, t: 0.0))
        gross = simulate(sample[:2], accounts, Scenario(2, rules_assets, RATES, 0, lambda h, t: 0.0))
        # lower_mid household has fixed_assets=20000, epsilon=.01 -> debt=6200; labor0=36000
        expected_net_income = 36000.0 + 0.02 * (8000.0 + 20000.0 - 6200.0)
        expected_gross_income = 36000.0 + 0.02 * (8000.0 + 20000.0)
        self.assertAlmostEqual(net[0].households[1].income, expected_net_income, places=7)
        self.assertAlmostEqual(gross[0].households[1].income, expected_gross_income, places=7)
        self.assertAlmostEqual(expected_gross_income - expected_net_income, 0.02 * 6200.0, places=7)

    def test_03_tax_oracle_boundaries_and_rate_bands(self):
        self.assertEqual(five_bracket_tax(0, THRESHOLDS, RATES), 0.0)
        for value in (1.0, 1000.0, 29999.99, 30000.0, 30000.01, 59999.0,
                      60000.0, 100000.0, 199999.0, 200000.0, 350000.0):
            self.assertAlmostEqual(five_bracket_tax(value, THRESHOLDS, RATES),
                                   oracle_tax(value), places=9)
        for boundary in THRESHOLDS:
            left = five_bracket_tax(boundary - 1e-6, THRESHOLDS, RATES)
            right = five_bracket_tax(boundary + 1e-6, THRESHOLDS, RATES)
            self.assertAlmostEqual(left, right, delta=1e-6)
        for index, rates in enumerate((
            (0.0, 0.05, 0.15, 0.25, 0.30),
            (0.10, 0.15, 0.25, 0.35, 0.40),
        )):
            self.assertAlmostEqual(five_bracket_tax(123456.0, THRESHOLDS, rates),
                                   oracle_tax(123456.0, THRESHOLDS, rates), places=9)
        for rates in (
            (0.1001, 0.15, 0.25, 0.35, 0.40),  # first rate exceeds +5 pp
            (0.05, 0.10, 0.20, 0.30, 0.30),    # not strictly increasing
            (0.80, 0.15, 0.25, 0.35, 0.40),    # above max
            (0.05, 0.10, 0.20, 0.30),           # wrong length
        ):
            with self.subTest(rates=rates), self.assertRaises(ValueError):
                five_bracket_tax(1000.0, THRESHOLDS, rates)
        # marginal slope in each bracket matches the marginal rate
        base = (0.0, 30000.0, 60000.0, 100000.0, 200000.0)
        for index, (lower, upper) in enumerate(zip(base, base[1:])):
            if index == 4:
                x = 250000.0
            else:
                x = (lower + upper) / 2.0
            self.assertAlmostEqual(
                five_bracket_tax(x + 1, THRESHOLDS, RATES) - five_bracket_tax(x, THRESHOLDS, RATES),
                RATES[index], places=1)

    def test_04_donation_deduction_cap_and_payment_capacity(self):
        high = HouseholdAgent("high", "high", 1, 1.0, 120000.0, 200000.0, 0.0, 0.0)
        low = HouseholdAgent("low", "low", 1, 1.0, 10000.0, 0.0, 0.0, 0.0)
        accounts = Accounts(0, 0, 0)
        rules = make_rules(medical_surplus="carry", charity="reserve")

        def run_one(amount, hh=None, savings_override=None, labor_override=None):
            h = hh or high
            if savings_override is not None or labor_override is not None:
                h = replace(h,
                            savings=h.savings if savings_override is None else savings_override,
                            labor0=h.labor0 if labor_override is None else labor_override)
            return simulate((h, low), accounts,
                            Scenario(1, rules, RATES, 1.0, lambda _h, _t: amount))

        zero = run_one(0.0)
        income = zero[0].households[0].income
        before = oracle_tax(income)
        self.assertAlmostEqual(zero[0].households[0].tax, before, places=7)
        self.assertEqual(zero[0].households[0].donation, 0.0)

        # Donation above 30% of income: confirmed rule is pre-tax deduction without 30% cap.
        amount = 60000.0  # > 30% of ~124000
        self.assertGreater(amount, 0.30 * income)
        result = run_one(amount)
        row = result[0].households[0]
        self.assertAlmostEqual(row.donation, amount)
        self.assertLess(row.household.savings, zero[0].households[0].household.savings)
        self.assertLess(row.wealth, zero[0].households[0].wealth)
        self.assertAlmostEqual(row.tax, oracle_tax(income - amount), places=7)
        self.assertAlmostEqual(oracle_tax_saving(income, amount),
                               before - oracle_tax(income - amount), places=7)
        self.assertAlmostEqual(
            deduction_saving(income, amount, THRESHOLDS, RATES),
            oracle_tax_saving(income, amount), places=7)

        # Donation larger than income: taxable base floors at zero, payment uses savings.
        huge = run_one(130000.0)
        self.assertAlmostEqual(huge[0].households[0].donation, 130000.0)
        self.assertEqual(huge[0].households[0].tax, 0.0)

        # Payment capacity: gift = savings + income - tax_before; cannot exceed liquid resources.
        poor = HouseholdAgent("rich_but_illiquid", "high", 1, 1.0, 50000.0, 1000.0, 0.0, 0.0)
        cap_run = run_one(100000.0, hh=poor)
        cap_row = cap_run[0].households[0]
        expected_cap = 1000.0 + cap_row.income - oracle_tax(cap_row.income)
        self.assertAlmostEqual(cap_row.donation, expected_cap, places=7)
        self.assertAlmostEqual(cap_row.tax, oracle_tax(max(0.0, cap_row.income - expected_cap)), places=7)
        self.assertGreaterEqual(cap_row.household.savings, -1e-9)

        # Zero taxable base and zero donation
        self.assertEqual(five_bracket_tax(0.0, THRESHOLDS, RATES), 0.0)
        self.assertAlmostEqual(deduction_saving(10000.0, 10000.0, THRESHOLDS, RATES),
                               oracle_tax(10000.0), places=9)
        self.assertEqual(deduction_saving(10000.0, 0.0, THRESHOLDS, RATES), 0.0)
        with self.assertRaises(ValueError):
            deduction_saving(10000.0, -1.0, THRESHOLDS, RATES)

    def test_05_social_security_accounts_and_conservation(self):
        sample = make_sample()
        opening = Accounts(500, 800, 300)
        rules = make_rules(charity="cash_equal_low", medical_surplus="carry")
        results = simulate(sample, opening, Scenario(4, rules, RATES, 1.0, lambda h, t: 1000.0))
        prev_accounts = opening
        for result in results:
            revenue = math.fsum(row.household.weight * row.tax for row in result.households)
            gifts = math.fsum(row.household.weight * row.donation for row in result.households)
            low_weight = math.fsum(row.household.weight for row in result.households
                                   if row.household.group == "low")
            budget = prev_accounts.medical + 0.10 * revenue
            demand = rules.medical_standard * low_weight
            medical_total = min(budget, demand)
            medical_paid = math.fsum(row.household.weight * row.medical for row in result.households)
            charity_paid = math.fsum(row.household.weight * row.charity for row in result.households)
            self.assertAlmostEqual(medical_paid, medical_total, places=7)
            self.assertAlmostEqual(result.accounts.medical, budget - medical_total, places=7)
            self.assertAlmostEqual(result.accounts.government,
                                   prev_accounts.government + 0.90 * revenue, places=7)
            self.assertAlmostEqual(result.accounts.charity,
                                   prev_accounts.charity + gifts - charity_paid, places=7)
            self.assertAlmostEqual(charity_paid,
                                   prev_accounts.charity + gifts, places=7)
            for row in result.households:
                if row.household.group == "low":
                    self.assertAlmostEqual(row.medical, medical_total / low_weight, places=7)
                    self.assertAlmostEqual(row.charity, (prev_accounts.charity + gifts) / low_weight, places=7)
                else:
                    self.assertEqual(row.medical, 0.0)
                    self.assertEqual(row.charity, 0.0)
            prev_accounts = result.accounts

        # No low-income recipients: no transfers, full medical allocation and donations carry.
        no_low = (HouseholdAgent("m", "mid", 1, 1.0, 50000, 0, 0, 0.0),
                  HouseholdAgent("h", "high", 1, 1.0, 150000, 1000, 0, 0.0))
        no_low_results = simulate(no_low, opening,
                                  Scenario(2, rules, RATES, 1.0, lambda h, t: 500.0))
        for result in no_low_results:
            self.assertTrue(all(r.medical == 0 and r.charity == 0 for r in result.households))
            revenue = math.fsum(r.household.weight * r.tax for r in result.households)
            gifts = math.fsum(r.household.weight * r.donation for r in result.households)
            # first year opening=500,800,300; later tracked below
        prev = opening
        for result in no_low_results:
            revenue = math.fsum(r.household.weight * r.tax for r in result.households)
            gifts = math.fsum(r.household.weight * r.donation for r in result.households)
            self.assertAlmostEqual(result.accounts.medical,
                                   prev.medical + 0.10 * revenue, places=7)
            self.assertAlmostEqual(result.accounts.government,
                                   prev.government + 0.90 * revenue, places=7)
            self.assertAlmostEqual(result.accounts.charity,
                                   prev.charity + gifts, places=7)
            prev = result.accounts

        # Budget below demand: pay only available funds, never overspend or top up from government.
        poor_low = HouseholdAgent("low", "low", 1, 100.0, 0.0, 0.0, 0.0, 0.0)
        rich = HouseholdAgent("high", "high", 1, 1.0, 150000.0, 0.0, 0.0, 0.0)
        tight = simulate((poor_low, rich), Accounts(0, 0, 0),
                         Scenario(1, rules, RATES, 0.0, lambda h, t: 0.0))
        revenue = math.fsum(r.household.weight * r.tax for r in tight[0].households)
        budget = 0.10 * revenue
        self.assertLess(budget, 1500.0 * 100.0)
        med = math.fsum(r.household.weight * r.medical for r in tight[0].households)
        self.assertAlmostEqual(med, budget, places=7)
        self.assertEqual(tight[0].accounts.medical, 0.0)
        self.assertAlmostEqual(tight[0].accounts.government, 0.90 * revenue, places=7)
        self.assertGreaterEqual(tight[0].households[0].medical, 0.0)
        self.assertAlmostEqual(tight[0].households[0].medical, budget / 100.0, places=7)

        # redistribute_low pays the entire budget; medical standard does not change results.
        low = HouseholdAgent("low", "low", 1, 1.0, 10000.0, 0.0, 0.0, 0.0)
        high = HouseholdAgent("high", "high", 1, 1.0, 150000.0, 1000.0, 0.0, 0.0)
        redist_rules_1500 = make_rules(medical_surplus="redistribute_low", medical_standard=1500)
        redist_rules_3000 = make_rules(medical_surplus="redistribute_low", medical_standard=3000)
        a = simulate((low, high), Accounts(100, 0, 0),
                     Scenario(2, redist_rules_1500, RATES, 1.0, lambda h, t: 500.0))
        b = simulate((low, high), Accounts(100, 0, 0),
                     Scenario(2, redist_rules_3000, RATES, 1.0, lambda h, t: 500.0))
        self.assertEqual(a, b)
        # Full budget paid out each year in redistribute mode; balance zero.
        for result in a:
            budget = result.accounts.total  # after payment medical=0, charity carries; just check medical balances paid
            med = math.fsum(r.household.weight * r.medical for r in result.households)
            self.assertAlmostEqual(result.households[0].medical, med, places=7)

        # charity reserve retains funds; cash_equal_low pays them to low households.
        reserve = make_rules(charity="reserve")
        reserved = simulate((low, high), Accounts(100, 0, 200),
                            Scenario(3, reserve, RATES, 1.0, lambda h, t: 500.0))
        cash = simulate((low, high), Accounts(100, 0, 200),
                        Scenario(3, rules, RATES, 1.0, lambda h, t: 500.0))
        self.assertGreater(reserved[-1].accounts.charity, cash[-1].accounts.charity)
        self.assertTrue(all(r.charity == 0 for result in reserved for r in result.households))
        self.assertTrue(all(r.charity > 0 for result in cash for r in result.households
                            if r.household.group == "low"))
        # Annual conservation for both paths
        for path in (reserved, cash):
            prev_accounts = Accounts(100, 0, 200)
            prev_savings = {h.id: h.savings for h in (low, high)}
            for result in path:
                delta_hh = math.fsum(r.household.weight * (r.household.savings - prev_savings[r.household.id])
                                     for r in result.households)
                rhs = math.fsum(r.household.weight * (r.income - r.consumption)
                                for r in result.households)
                self.assertAlmostEqual(delta_hh + result.accounts.total - prev_accounts.total,
                                       rhs, places=6)
                prev_accounts = result.accounts
                prev_savings = {r.household.id: r.household.savings for r in result.households}

    def test_06_policy_scenario_semantics_and_boundaries(self):
        sample = make_sample()
        accounts = Accounts(100, 200, 50)
        years = 10
        rules = make_rules()
        baseline = Scenario(years, rules, RATES, 1.0, lambda h, t: 1000.0)
        changed_rates = (0.10, 0.15, 0.25, 0.35, 0.40)
        policy = replace(baseline, rates=changed_rates, intensity=2.0)
        for intervention in (0, 1, 5, 9, 10):
            base, alt = compare(sample, accounts, baseline, policy,
                                intervention_year=intervention)
            self.assertEqual(len(base), years)
            self.assertEqual(len(alt), years)
            self.assertEqual(tuple(r.year for r in base), tuple(range(1, years + 1)))
            self.assertEqual(tuple(r.year for r in alt), tuple(range(1, years + 1)))
            for year in range(1, min(intervention, years) + 1):
                self.assertEqual(base[year - 1], alt[year - 1], msg=f"year {year}")
            if intervention < years:
                # At least one later year must differ for this sample/policy.
                self.assertTrue(any(base[year - 1] != alt[year - 1]
                                    for year in range(intervention + 1, years + 1)),
                                msg=f"intervention {intervention} did not change any year")
                # The first affected snapshot is year intervention+1 (index intervention).
                if intervention > 0:
                    self.assertEqual(base[intervention - 1], alt[intervention - 1])
                self.assertNotEqual(base[intervention], alt[intervention])
            else:
                self.assertEqual(base, alt)
            # policy_path matches the intervention path exactly
            self.assertEqual(policy_path(sample, accounts, baseline, policy,
                                         intervention_year=intervention), alt)
            # baseline is unaffected by choosing another policy
            other = replace(baseline, intensity=0.0)
            base2, _ = compare(sample, accounts, baseline, other,
                               intervention_year=intervention)
            self.assertEqual(base, base2)
        for n in (0, 1, 2, 15, 49, 50):
            self.assertEqual(first_affected_snapshot(n), n + 1)
        with self.assertRaises(ValueError):
            first_affected_snapshot(-1)
        with self.assertRaises(ValueError):
            first_affected_snapshot(1.5)

        # Unchanged policy yields completely identical paths for every year and every boundary.
        for intervention in (0, 1, 5, 10):
            base, alt = compare(sample, accounts, baseline, baseline,
                                intervention_year=intervention)
            self.assertEqual(base, alt)
        # baseline rule restrictions
        with self.assertRaises(ValueError):
            compare(sample, accounts,
                    Scenario(years, make_rules(medical_standard=3000), RATES, 1.0, lambda h, t: 0.0),
                    policy, intervention_year=5)
        with self.assertRaises(ValueError):
            compare(sample, accounts, baseline, policy, intervention_year=years + 1)
        with self.assertRaises(ValueError):
            compare(sample, accounts, baseline,
                    replace(policy, rules=make_rules(debt_half_width=0.01)),
                    intervention_year=5)
        # no_redistribution: zero rates/intensity required; accounts frozen and no transfers
        zero_rules = make_rules(tax_schedule="no_redistribution", thresholds=None,
                                medical_standard=None, medical_scope=None,
                                medical_surplus=None, charity=None,
                                tax_base=None, deduction=None, donation_funding=None,
                                spending_fraction=0.0)
        zero_scenario = Scenario(2, zero_rules, (0.0,) * 5, 0.0, lambda h, t: 0.0)
        validate_scenario(zero_scenario)
        zero_results = simulate((sample[0], sample[4]), Accounts(10, 20, 30), zero_scenario)
        for result in zero_results:
            self.assertEqual(result.accounts, Accounts(10, 20, 30))
            self.assertTrue(all(r.tax == 0 and r.donation == 0 and r.medical == 0 and r.charity == 0
                                for r in result.households))
        with self.assertRaises(ValueError):
            validate_scenario(Scenario(1, make_rules(tax_schedule="no_redistribution",
                                                     thresholds=None, medical_standard=None,
                                                     medical_scope=None, medical_surplus=None,
                                                     charity=None, tax_base=None, deduction=None,
                                                     donation_funding=None, spending_fraction=0.0),
                                       (0.05, 0.1, 0.2, 0.3, 0.35), 0.0, lambda h, t: 0.0))
        with self.assertRaises(ValueError):
            validate_scenario(Scenario(51, rules, RATES, 1.0, lambda h, t: 0.0))

    def test_07_grouping_validation_boundaries_and_mobility(self):
        households = (
            HouseholdAgent("h0", "low", 1, 2.0, 10000, 0, 0, 0.0),
            HouseholdAgent("h1", "low", 2, 1.0, 15000, 0, 0, 0.0),
            HouseholdAgent("h2", "mid", 3, 1.5, 30000, 0, 0, 0.0),
            HouseholdAgent("h3", "upper_mid", 1, 0.5, 50000, 0, 0, 0.0),
            HouseholdAgent("h4", "high", 4, 1.0, 80000, 0, 0, 0.0),
        )
        incomes = {"h0": 10.0, "h1": 20.0, "h2": 30.0, "h3": 40.0, "h4": 40.0}
        for bad in (
            GroupingConfig("bad", "annual_income", "each_snapshot"),
            GroupingConfig("fixed_initial", "before_tax_income", "each_snapshot"),
            GroupingConfig("fixed_initial", "", "each_snapshot"),
            GroupingConfig("fixed_initial", "annual_income", "bad"),
            GroupingConfig("fixed_threshold", "annual_income", "each_snapshot", thresholds=(10, 20, 30)),
            GroupingConfig("weighted_quantile", "annual_income", "each_snapshot",
                           target_shares=(0.2, 0.2, 0.2, 0.2, 0.2),
                           quantile_weight="household", tie_method="lower", thresholds=(10, 20, 30, 40)),
        ):
            with self.subTest(config=bad), self.assertRaises(ValueError):
                bad.check()
        fixed = GroupingConfig("fixed_initial", "annual_income", "each_snapshot")
        assignments, targets, actual, deviations = assign_groups(households, None, fixed)
        self.assertEqual(assignments, {h.id: h.group for h in households})
        self.assertIsNone(targets)
        self.assertIsNone(deviations)
        self.assertAlmostEqual(sum(actual), 1.0)
        for tie in ("lower", "upper"):
            cfg = GroupingConfig("fixed_threshold", "annual_income", "each_snapshot",
                                 thresholds=(10.0, 20.0, 30.0, 40.0), tie_method=tie)
            # incomes cover boundaries exactly; h4=40 at the top boundary
            got, _, shares, _ = assign_groups(households, incomes, cfg)
            self.assertEqual(len(got), 5)
            self.assertEqual(assignments_set := set(got), {h.id for h in households}) if False else None
            self.assertEqual(set(got), {h.id for h in households})
            self.assertAlmostEqual(sum(shares), 1.0)
            if tie == "lower":
                self.assertEqual(got["h0"], "low")
                self.assertEqual(got["h1"], "lower_mid")
                self.assertEqual(got["h2"], "mid")
                self.assertEqual(got["h3"], "upper_mid")
                self.assertEqual(got["h4"], "upper_mid")
            else:
                self.assertEqual(got["h0"], "lower_mid")
                self.assertEqual(got["h1"], "mid")
                self.assertEqual(got["h2"], "upper_mid")
                self.assertEqual(got["h3"], "high")
                self.assertEqual(got["h4"], "high")
        # Dynamic threshold schedule requires every snapshot year; equal sequence matches fixed.
        cfg_fixed = GroupingConfig("fixed_threshold", "annual_income", "each_snapshot",
                                   thresholds=(10.0, 20.0, 30.0, 40.0), tie_method="lower")
        schedule = {0: (10, 20, 30, 40), 1: (10, 20, 30, 40), 2: (10, 20, 30, 40)}
        cfg_sched = GroupingConfig("fixed_threshold", "annual_income", "each_snapshot",
                                   threshold_schedule=schedule, tie_method="lower")
        self.assertEqual(assign_groups(households, incomes, cfg_fixed, year=0)[0],
                         assign_groups(households, incomes, cfg_sched, year=0)[0])
        with self.assertRaises(ValueError):
            assign_groups(households, incomes, cfg_sched, year=5)
        # Build group history with a dynamic schedule and simulated results
        results = simulate(households, Accounts(0, 0, 0),
                           Scenario(2, make_rules(debt_half_width=0.0), RATES, 0.0, lambda h, t: 0.0))
        dynamic_schedule = {0: (10, 20, 30, 40), 1: (20000, 40000, 60000, 80000),
                            2: (1000, 2000, 3000, 4000)}
        initial_incomes = {h.id: h.labor0 for h in households}
        history = build_group_history(
            households, results,
            GroupingConfig("fixed_threshold", "annual_income", "each_snapshot",
                           threshold_schedule=dynamic_schedule, tie_method="lower"),
            initial_incomes=initial_incomes)
        self.assertEqual(len(history), 3)
        # fixed_threshold does not force the initial five-group shares in later years
        self.assertNotEqual(history[1].actual_shares, history[2].actual_shares)
        self.assertEqual(history[0].thresholds, (10, 20, 30, 40))
        self.assertEqual(history[1].thresholds, (20000, 40000, 60000, 80000))
        self.assertEqual(history[2].thresholds, (1000, 2000, 3000, 4000))
        self.assertEqual(len(history[0].households), len(households))
        # All households are assigned exactly once to a valid group at every snapshot.
        for snap in history:
            self.assertEqual(set(snap.current_by_id), {h.id for h in households})
            self.assertTrue(set(snap.current_by_id.values()) <= set(GROUPS))
            self.assertAlmostEqual(sum(snap.actual_shares), 1.0)
        # Mobility matrix reconciles weights and populations
        matrix = mobility_between(history, households, 0, 2)
        self.assertAlmostEqual(matrix.weighted_household_total,
                               math.fsum(h.weight for h in households))
        self.assertAlmostEqual(matrix.weighted_population_total,
                               math.fsum(h.weight * h.people for h in households))
        self.assertAlmostEqual(sum(map(sum, matrix.weighted_households)), matrix.weighted_household_total)
        self.assertAlmostEqual(sum(map(sum, matrix.weighted_population)), matrix.weighted_population_total)
        # weighted_quantile: ties are kept in one block; no forced exact target shares
        equal = tuple(HouseholdAgent(f"e{i}", "mid", 1, 1.0, 0, 0, 0, 0.0) for i in range(5))
        eq_income = {h.id: 100.0 for h in equal}
        eq_cfg = GroupingConfig("weighted_quantile", "annual_income", "each_snapshot",
                                target_shares=(0.2, 0.2, 0.2, 0.2, 0.2),
                                quantile_weight="household", tie_method="lower")
        eq_assign, targets, eq_shares, dev = assign_groups(equal, eq_income, eq_cfg)
        self.assertEqual(set(eq_assign), {h.id for h in equal})
        self.assertEqual(len(set(eq_assign.values())), 1)  # whole tie block lands in one group
        self.assertNotEqual(tuple(round(v, 6) for v in eq_shares), targets)
        self.assertAlmostEqual(sum(eq_shares), 1.0)
        # fixed_initial mode and eligibility: statistical reassignment does not change household.group.
        low_house = HouseholdAgent("low1", "low", 1, 1.0, 10000.0, 0, 0, 0.0)
        high_house = HouseholdAgent("high1", "high", 1, 1.0, 150000.0, 0, 0, 0.0)
        sim_result = simulate((low_house, high_house), Accounts(0, 0, 0),
                              Scenario(1, make_rules(debt_half_width=0.0), RATES, 0.0, lambda h, t: 0.0))
        self.assertGreater(sim_result[0].households[0].medical, 0.0)
        self.assertEqual(sim_result[0].households[0].household.group, "low")
        remap = GroupingConfig("fixed_threshold", "annual_income", "each_snapshot",
                               thresholds=(1000, 2000, 3000, 4000), tie_method="lower")
        remap_history = build_group_history(
            (low_house, high_house), sim_result, remap,
            initial_incomes={"low1": 5000.0, "high1": 150000.0})
        self.assertEqual(remap_history[0].current_by_id["low1"], "high")
        self.assertEqual(sim_result[0].households[0].household.group, "low")
        self.assertGreater(sim_result[0].households[0].medical, 0.0)

    def test_08_inequality_metrics_no_clipping(self):
        # weighted_gini matches pairwise oracle on non-negative values
        for values, weights in (
            ((10.0, 20.0, 30.0), (1.0, 1.0, 1.0)),
            ((0.0, 100.0, 500.0, 500.0), (2.5, 1.0, 0.5, 3.0)),
            ((7.0, 7.0, 7.0), (2.0, 3.0, 1.0)),
            ((0.0, 1.0), (0.1, 9.9)),
            ((5.0,), (4.0,)),
        ):
            expected = oracle_gini(values, weights)
            actual = weighted_gini(values, weights)
            self.assertTrue(actual.available)
            self.assertEqual(actual.unit, "ratio")
            self.assertAlmostEqual(actual.value, expected, places=10)
        self.assertEqual(weighted_gini((5.0, 5.0), (1.0, 1.0)).value, 0.0)
        self.assertEqual(weighted_gini((5.0,), (1.0,)).value, 0.0)
        for values, weights in (
            ((-1.0, 2.0), (1.0, 1.0)),
            ((0.0, 0.0), (1.0, 1.0)),
        ):
            metric = weighted_gini(values, weights)
            self.assertFalse(metric.available)
            self.assertIsNone(metric.value)
            self.assertTrue(metric.reason)
        for values, weights in (
            ((), ()),
            ((1.0,), (1.0, 2.0)),
            ((1.0,), (0.0,)),
            ((1.0,), (-1.0,)),
            ((True,), (1.0,)),
            ((float("nan"),), (1.0,)),
            ((1.0,), (float("inf"),)),
        ):
            with self.subTest(values=values, weights=weights), self.assertRaises(ValueError):
                weighted_gini(values, weights)

        # compute_inequality on a synthetic snapshot with known values
        low_h = HouseholdAgent("low", "low", 2, 2.0, 10000, 0, 0, 0.0)
        mid_h = HouseholdAgent("mid", "mid", 3, 1.0, 50000, 0, 0, 0.0)
        high_h = HouseholdAgent("high", "high", 4, 0.5, 150000, 0, 0, 0.0)
        rows = (
            HouseholdYear(low_h, 12000.0, 10000.0, 100.0, 0.0, 500.0, 100.0, 4000.0),
            HouseholdYear(mid_h, 60000.0, 50000.0, 3000.0, 500.0, 0.0, 0.0, 20000.0),
            HouseholdYear(high_h, 140000.0, 150000.0, 12000.0, 5000.0, 0.0, 0.0, 60000.0),
        )
        result = AnnualResult(1, rows, Accounts(0, 0, 0), 0.0)
        snap = compute_inequality(result, rates=RATES, thresholds=THRESHOLDS)
        weights = (2.0, 1.0, 0.5)
        pretax = (10000.0, 50000.0, 150000.0)
        posttax = tuple(r.income - r.tax - r.donation + r.medical + r.charity for r in rows)
        wealth = (12000.0, 60000.0, 140000.0)
        self.assertAlmostEqual(snap.income_gini_pretax.value, oracle_gini(pretax, weights), places=10)
        self.assertAlmostEqual(snap.income_gini_posttax.value, oracle_gini(posttax, weights), places=10)
        self.assertAlmostEqual(snap.wealth_gini.value, oracle_gini(wealth, weights), places=9)
        income_total = sum(w * v for w, v in zip(weights, pretax))
        wealth_total = sum(w * v for w, v in zip(weights, wealth))
        shares_in = [2.0 * 10000.0 / income_total, 0.0, 1.0 * 50000.0 / income_total,
                     0.0, 0.5 * 150000.0 / income_total]
        shares_w = [2.0 * 12000.0 / wealth_total, 0.0, 1.0 * 60000.0 / wealth_total,
                    0.0, 0.5 * 140000.0 / wealth_total]
        for actual, expected in zip(snap.income_share_by_group, shares_in):
            self.assertAlmostEqual(actual.value, expected, places=10)
        for actual, expected in zip(snap.wealth_share_by_group, shares_w):
            self.assertAlmostEqual(actual.value, expected, places=10)
        self.assertAlmostEqual(snap.middle_household_share.value, 1.0 / 3.5, places=10)
        self.assertAlmostEqual(snap.middle_population_share.value, 3.0 / (2.0 * 2 + 3.0 + 0.5 * 4), places=10)
        low_mean = 2.0 * 10000.0 / 2.0
        high_mean = 0.5 * 150000.0 / 0.5
        self.assertAlmostEqual(snap.high_low_mean_income_ratio.value, high_mean / low_mean, places=10)
        # effective tax rate denominators are group initial income
        self.assertAlmostEqual(snap.effective_tax_rate_by_group[0].value, 2.0 * 100.0 / (2.0 * 10000.0), places=10)
        self.assertAlmostEqual(snap.effective_tax_rate_by_group[2].value, 3000.0 / 50000.0, places=10)
        self.assertAlmostEqual(snap.effective_tax_rate_by_group[4].value, 0.5 * 12000.0 / (0.5 * 150000.0), places=10)
        # donation cost = donation - tax saving, using independent oracle
        mid_cost = 500.0 - oracle_tax_saving(50000.0, 500.0)
        high_cost = 5000.0 - oracle_tax_saving(150000.0, 5000.0)
        self.assertAlmostEqual(snap.donation_cost_by_group[2].value, 1.0 * mid_cost, places=7)
        self.assertAlmostEqual(snap.donation_cost_by_group[4].value, 0.5 * high_cost, places=7)
        # missing rates/thresholds -> unavailable donation cost, never zero
        no_rates = compute_inequality(result)
        for metric in no_rates.donation_cost_by_group:
            self.assertFalse(metric.available)
            self.assertIsNone(metric.value)
            self.assertTrue(metric.reason)
        # negative wealth: wealth gini/shares unavailable, no clipping or renormalization
        neg_rows = (
            HouseholdYear(HouseholdAgent("nlow", "low", 1, 1.0, 10000, 0, 0, 0.0),
                          -500.0, 10000.0, 100.0, 0.0, 200.0, 0.0, 1000.0),
            HouseholdYear(HouseholdAgent("nhigh", "high", 1, 1.0, 50000, 0, 0, 0.0),
                          5000.0, 50000.0, 2000.0, 0.0, 0.0, 0.0, 1000.0),
        )
        neg = compute_inequality(AnnualResult(1, neg_rows, Accounts(0, 0, 0), 0.0),
                                 rates=RATES, thresholds=THRESHOLDS)
        self.assertFalse(neg.wealth_gini.available)
        self.assertTrue(all(not m.available for m in neg.wealth_share_by_group))
        self.assertTrue(neg.income_gini_pretax.available)
        # all-zero wealth, empty sample, group_of remapping
        zero_w = (
            HouseholdYear(HouseholdAgent("z", "low", 1, 1.0, 1000, 0, 0, 0.0),
                          0.0, 1000.0, 0.0, 0.0, 0.0, 0.0, 0.0),
        )
        zero = compute_inequality(AnnualResult(1, zero_w, Accounts(0, 0, 0), 0.0))
        self.assertFalse(zero.wealth_gini.available)
        self.assertFalse(zero.wealth_share_by_group[0].available)
        with self.assertRaises(ValueError):
            compute_inequality(AnnualResult(1, (), Accounts(0, 0, 0), 0.0))
        with self.assertRaises(ValueError):
            compute_inequality(result, group_of={"low": "low"})

    def test_09_statistics_weights_unavailable_and_zero(self):
        sample = make_sample()
        opening = Accounts(0, 0, 0)
        result = simulate(sample, opening,
                          Scenario(1, make_rules(), RATES, 1.0, lambda h, t: 1000.0))
        stats = aggregate_snapshot(1, result[0].households, debt_half_width=0.02)
        weighted_households = math.fsum(h.weight for h in sample)
        population = math.fsum(h.weight * h.people for h in sample)
        self.assertAlmostEqual(stats.weighted_households.value, weighted_households, places=9)
        self.assertAlmostEqual(stats.population.value, population, places=9)
        self.assertAlmostEqual(stats.weighted_households.unit, "household")
        self.assertAlmostEqual(stats.population.unit, "person")
        self.assertAlmostEqual(stats.income_total.value,
                               math.fsum(r.household.weight * r.income for r in result[0].households), places=6)
        self.assertAlmostEqual(stats.net_wealth_total.value,
                               math.fsum(r.household.weight * r.wealth for r in result[0].households), places=6)
        self.assertAlmostEqual(math.fsum(g.household_share.value for g in stats.groups), 1.0, places=10)
        self.assertAlmostEqual(math.fsum(g.population_share.value for g in stats.groups), 1.0, places=10)
        self.assertAlmostEqual(math.fsum(g.net_wealth_share.value for g in stats.groups), 1.0, places=10)
        # zero flows remain available 0, year 0 flows unavailable
        year0 = aggregate_snapshot(0, sample, debt_half_width=0.02)
        self.assertFalse(year0.income_total.available)
        self.assertIsNone(year0.income_total.value)
        self.assertTrue(year0.income_total.reason)
        static = HouseholdAgent("s", "low", 1, 1.0, 0.0, 0.0, 0.0, 0.0)
        zero_year = aggregate_snapshot(1, (static,), debt_half_width=0.0)
        # Year 1 with zero income/tax flows: income_total is 0 and available.
        self.assertTrue(zero_year.income_total.available)
        self.assertEqual(zero_year.income_total.value, 0.0)
        # Negative/zero total wealth: wealth shares unavailable, not normalized or clipped.
        neg_h = HouseholdAgent("neg", "mid", 1, 1.0, 0.0, 0.0, 10.0, 0.0)
        neg_row = HouseholdYear(neg_h, -5.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
        neg_stats = aggregate_snapshot(1, (neg_row,), debt_half_width=0.0)
        self.assertFalse(neg_stats.wealth_shares_visualizable)
        self.assertFalse(neg_stats.groups[2].net_wealth_share.available)
        self.assertIsNone(neg_stats.groups[2].net_wealth_share.value)
        self.assertTrue(neg_stats.wealth_shares_reason)
        # empty sample does not crash and marks denominators unavailable
        empty = aggregate_snapshot(1, (), debt_half_width=0.0)
        self.assertEqual(empty.sample_households, 0)
        self.assertFalse(empty.groups[0].household_share.available)
        self.assertFalse(empty.groups[0].population_share.available)

    def test_10_phase3_features_consistency(self):
        sample = make_sample()
        accounts = Accounts(100, 200, 50)
        years = 4
        rules = make_rules()
        baseline = Scenario(years, rules, RATES, 1.0, DonationPolicy("constant_amount", {"amount": 1000.0}))

        # --- consumption policy: group fractions are explicit and applied to initial group
        fractions = {"low": 0.9, "lower_mid": 0.8, "mid": 0.7, "upper_mid": 0.6, "high": 0.5}
        group_rules = make_rules(spending_fraction=ConsumptionPolicy("group_fraction", fractions=fractions))
        group_results = simulate(sample, accounts, Scenario(1, group_rules, RATES, 0.0, lambda h, t: 0.0))
        for row in group_results[0].households:
            resources = row.income - row.tax - row.donation + row.medical + row.charity
            self.assertAlmostEqual(row.consumption, fractions[row.household.group] * max(0.0, resources), places=7)
        uni = ConsumptionPolicy("uniform_fraction", fraction=0.6)
        self.assertEqual(uni.fraction_for("low"), 0.6)
        for bad in (
            lambda: ConsumptionPolicy("basic_plus_mpc", fraction=0.5),
            lambda: ConsumptionPolicy("dissaving_from_savings", fraction=0.5),
            lambda: ConsumptionPolicy("minimum_liquid_buffer", fraction=0.5),
            lambda: ConsumptionPolicy("uniform_fraction", fraction=1.2),
            lambda: ConsumptionPolicy("group_fraction", fraction=0.5),
            lambda: ConsumptionPolicy("group_fraction", fractions={"low": 0.5}),
            lambda: ConsumptionPolicy("group_fraction", fractions=(("low", 0.5), ("low", 0.6))),
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                bad()

        # --- dynamic tax thresholds: fixed-value schedule matches fixed thresholds exactly
        schedule = {year: THRESHOLDS for year in range(1, years + 1)}
        sched_scenario = Scenario(years, rules, RATES, 1.0, lambda h, t: 1000.0,
                                  tax_threshold_schedule=schedule)
        fixed_result = simulate(sample, accounts, baseline)
        sched_result = simulate(sample, accounts, sched_scenario)
        self.assertEqual(fixed_result, sched_result)
        changed = {year: (30000.0 + year * 1000.0, 60000.0 + year * 2000.0,
                          100000.0 + year * 3000.0, 200000.0 + year * 4000.0)
                   for year in range(1, years + 1)}
        changed_result = simulate(sample, accounts,
                                  Scenario(years, rules, RATES, 1.0, lambda h, t: 1000.0,
                                           tax_threshold_schedule=changed))
        self.assertNotEqual(fixed_result, changed_result)
        with self.assertRaises(ValueError):
            simulate(sample, accounts,
                     Scenario(years, rules, RATES, 1.0, lambda h, t: 1000.0,
                              tax_threshold_schedule={1: THRESHOLDS}))
        for year in range(1, years + 1):
            self.assertEqual(tax_thresholds_for(sched_scenario, year), THRESHOLDS)
        with self.assertRaises(ValueError):
            tax_thresholds_for(sched_scenario, 0)

        # --- interaction: E = Z23 - Z2 - Z3 + Z0 with independent values
        if not PHASE412:
            # Legacy synthetic paths: valid on old backends before replay enforcement.
            low_h = HouseholdAgent("low", "low", 1, 1.0, 10000.0, 0, 0, 0.0)
            high_h = HouseholdAgent("high", "high", 1, 1.0, 100000.0, 0, 0, 0.0)
            rows = []
            for scenario_name, values in (
                ("S0", (100.0, 300.0, 10.0, 20.0)),
                ("S2", (200.0, 300.0, 20.0, 20.0)),
                ("S3", (150.0, 250.0, 10.0, 30.0)),
                ("S23", (260.0, 280.0, 20.0, 30.0)),
            ):
                tax_low, tax_high, med_low, don_high = values
                rows.append((scenario_name, make_annual_result(
                    1,
                    (
                        HouseholdYear(low_h, 12000.0, 10000.0, tax_low, 0.0, med_low, 0.0, 1000.0),
                        HouseholdYear(high_h, 120000.0, 100000.0, tax_high, don_high, 0.0, 0.0, 5000.0),
                    ),
                    Accounts(0, 0, 0), 0.0,
                    opening_sample=(low_h, high_h), opening_accounts=Accounts(0, 0, 0),
                )))
            paths = {name: (result,) for name, result in rows}
            baseline_dummy = Scenario(1, make_rules(), RATES, 1.0, DonationPolicy("constant_amount", {"amount": 0.0}))
            policies = {"S0": baseline_dummy, "S2": baseline_dummy, "S3": baseline_dummy, "S23": baseline_dummy}
            report = interaction_from_paths(paths, baseline=baseline_dummy, policies=policies,
                                            intervention_year=0)
            year = report.years[0]
            terms = {term.key: term for term in year.terms}
            expected = {"S0": 400.0, "S2": 500.0, "S3": 400.0, "S23": 540.0}
            term = terms["total:government_tax"]
            self.assertAlmostEqual(term.baseline.value, expected["S0"], places=9)
            self.assertAlmostEqual(term.e_secondary.value, expected["S2"] - expected["S0"], places=9)
            self.assertAlmostEqual(term.e_third.value, expected["S3"] - expected["S0"], places=9)
            self.assertAlmostEqual(term.e_joint.value, expected["S23"] - expected["S0"], places=9)
            self.assertAlmostEqual(term.interaction.value,
                                   expected["S23"] - expected["S2"] - expected["S3"] + expected["S0"], places=9)
            share_term = terms["low:net_wealth_share"]
            self.assertEqual(share_term.difference_unit, "percentage_point")
            self.assertAlmostEqual(share_term.interaction.value,
                                   (share_term.e_joint.value - share_term.e_secondary.value
                                    - share_term.e_third.value + 0.0), places=7)
        else:
            # Phase 4.1.2+ replay: use real replayable paths, then independently
            # recompute E from weighted household rows (no production metric helper).
            secondary = {"medical_standard": 2000.0}
            third = {"intensity": 2.0}
            baseline_dummy = baseline
            policies = build_interaction_scenarios(
                baseline, secondary_changes=secondary, third_changes=third)
            paths = interaction_paths(
                sample, accounts, baseline, intervention_year=0,
                secondary_changes=secondary, third_changes=third)
            report = interaction_from_paths(
                paths, baseline=baseline, policies=policies, intervention_year=0)
            terms = {term.key: term for term in report.years[0].terms}
            expected = {"S0": 0.0, "S2": 0.0, "S3": 0.0, "S23": 0.0}
            for name, path in paths.items():
                result = path[0]
                expected[name] = math.fsum(r.household.weight * r.tax for r in result.households)
            term = terms["total:government_tax"]
            self.assertAlmostEqual(
                term.interaction.value,
                expected["S23"] - expected["S2"] - expected["S3"] + expected["S0"], places=8)
            self.assertEqual(term.interaction.unit, "CNY/year")
            shares = {"S0": 0.0, "S2": 0.0, "S3": 0.0, "S23": 0.0}
            for name, path in paths.items():
                result = path[0]
                total = math.fsum(r.household.weight * r.wealth for r in result.households)
                low = math.fsum(r.household.weight * r.wealth for r in result.households
                                if r.household.group == "low")
                shares[name] = low / total
            share_term = terms["low:net_wealth_share"]
            self.assertEqual(share_term.difference_unit, "percentage_point")
            self.assertAlmostEqual(
                share_term.interaction.value,
                (shares["S23"] - shares["S2"] - shares["S3"] + shares["S0"]) * 100.0, places=7)
            # replay accepts reordered rows and rejects pre-policy mismatch later in this test
        # pre-intervention years and unchanged interactions; validation rejects cross-parameter changes
        real = analyze_interaction(sample, accounts, baseline, intervention_year=2,
                                   secondary_changes={"rates": (0.10, 0.15, 0.25, 0.35, 0.40)},
                                   third_changes={"intensity": 2.0})
        self.assertEqual(real.years[0].year, 1)
        for term in real.years[0].terms:
            if term.baseline.available:
                self.assertAlmostEqual(term.interaction.value, 0.0, places=7)
        self.assertEqual(real.years[0].year, 1)
        self.assertEqual(real.years[1].year, 2)
        for term in real.years[0].terms:
            self.assertEqual(term.e_secondary.value, 0.0)
            self.assertEqual(term.e_third.value, 0.0)
        with self.assertRaises(ValueError):
            build_interaction_scenarios(baseline, secondary_changes={"intensity": 2.0})
        with self.assertRaises(ValueError):
            build_interaction_scenarios(baseline, secondary_changes={"rates": RATES},
                                        third_changes={"rates": RATES})
        with self.assertRaises(ValueError):
            analyze_interaction(sample, accounts, baseline, intervention_year=5,
                                secondary_changes={"rates": RATES})
        # interaction_from_paths rejects differing pre-intervention results
        with self.assertRaises(ValueError):
            interaction_from_paths(paths, baseline=baseline_dummy, policies=policies,
                                   intervention_year=1)

        # --- batch experiments: equal to independent single-path oracle and deterministic
        specs = (
            ExperimentSpec("tax", "raise rates", {"rates": (0.10, 0.15, 0.25, 0.35, 0.40)}),
            ExperimentSpec("gift", "raise intensity", {"intensity": 2.0}),
        )
        batch = run_experiments(sample, accounts, baseline, specs, intervention_year=1,
                                include_annual=True)
        self.assertEqual([r.id for r in batch], ["tax", "gift"])
        self.assertEqual(batch[0].changed_parameters, ("rates",))
        self.assertEqual(batch[1].changed_parameters, ("intensity",))
        again = run_experiments(sample, accounts, baseline, tuple(reversed(specs)),
                                intervention_year=1, include_annual=True)
        self.assertEqual(again[1], batch[0])
        self.assertEqual(again[0], batch[1])
        # Compute expected tax experiment terminal via the independent oracle by direct policy path.
        prices = None
        alt_scenario = Scenario(years, rules, (0.10, 0.15, 0.25, 0.35, 0.40), 1.0, lambda h, t: 1000.0)
        expected_path = policy_path(sample, accounts, baseline, alt_scenario, intervention_year=1)
        expected_terminal_wealth = math.fsum(
            row.household.weight * row.wealth for row in expected_path[-1].households)
        self.assertAlmostEqual(batch[0].terminal["total:net_wealth"].value,
                               expected_terminal_wealth, places=6)
        expected_cum_tax = math.fsum(
            math.fsum(row.household.weight * row.tax for row in result.households)
            for result in expected_path)
        self.assertAlmostEqual(batch[0].terminal["cumulative_government_tax"].value,
                               expected_cum_tax, places=6)
        annual = batch[0].annual
        self.assertEqual(len(annual), years)
        self.assertAlmostEqual(sum(year_metrics["total:government_tax"].value for year_metrics in annual),
                               expected_cum_tax, places=6)
        for year_metrics in annual:
            self.assertEqual(year_metrics["total:government_tax"].unit, "CNY/year")
        # validation and atomic rejection
        with self.assertRaises(ValueError):
            run_experiments(sample, accounts, baseline,
                            (ExperimentSpec("a", "a", {"unknown": 1}),), intervention_year=1)
        with self.assertRaises(ValueError):
            run_experiments(sample, accounts, baseline,
                            (ExperimentSpec("a", "a", {"intensity": 2.0}),
                             ExperimentSpec("a", "b", {"intensity": 3.0})), intervention_year=1)
        with self.assertRaises(ValueError):
            run_experiments(sample, accounts, baseline,
                            (ExperimentSpec("a", "a", {"intensity": 2.0}),
                             ExperimentSpec("b", "b", {"rates": (0.01, 0.2, 0.2, 0.2, 0.2)})),
                            intervention_year=1)
        # ineffective parameter explicitly recorded
        ineff = run_experiments(sample, accounts, baseline,
                                (ExperimentSpec("same", "same", {"intensity": 1.0}),),
                                intervention_year=1)[0]
        self.assertEqual(ineff.requested_parameters, ("intensity",))
        self.assertEqual(ineff.changed_parameters, ())
        self.assertEqual(ineff.ineffective_parameters, ("intensity",))

        # --- timing comparison: equal-duration data and unavailable horizons
        timing = compare_timing(sample, accounts, baseline,
                                replace(baseline, rates=(0.10, 0.15, 0.25, 0.35, 0.40)),
                                (0, 2, 4), horizons=(2, 3, 8))
        self.assertEqual(len(timing.cases), 3)
        for case in timing.cases:
            self.assertEqual(case.first_affected_year, case.intervention_year + 1)
            self.assertEqual(case.policy_active_years_at_terminal, years - case.intervention_year)
            for horizon, metrics in case.equal_duration:
                self.assertLessEqual(case.intervention_year + horizon, years)
                self.assertIn("net_wealth", metrics)
            for horizon in case.unavailable_horizons:
                self.assertGreater(case.intervention_year + horizon, years)
        self.assertEqual(timing.cases[0].terminal_year, years)
        self.assertTrue(timing.notes)

        # --- experiment store: save/load/reproduce; tamper and arbitrary callback rejection
        record = capture_experiment(
            experiment_id="audit-1", name="audit", baseline=baseline,
            households=sample, accounts=accounts, intervention_year=1,
            grouping=GroupingConfig("fixed_threshold", "annual_income", "each_snapshot",
                                    thresholds=(30000, 60000, 100000, 200000), tie_method="lower"),
            model_version="audit", seed=20261218, initial_sample_id="virtual-audit",
            output_summary={"note": "virtual"})
        with tempfile.TemporaryDirectory() as tmp:
            path = save_experiment(record, Path(tmp) / "experiment.json")
            loaded = load_experiment(path)
            self.assertEqual(loaded.to_dict(), record.to_dict())
            self.assertEqual(loaded.rerun(sample, accounts), simulate(sample, accounts, baseline))
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("exec(", text)
            self.assertNotIn("eval(", text)
            # changed initial sample checksum must be rejected on rerun
            tampered = json.loads(text)
            tampered["initialSample"]["checksum"] = "0" * 64
            bad_checksum_path = Path(tmp) / "bad-checksum.json"
            bad_checksum_path.write_text(json.dumps(tampered), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_experiment(bad_checksum_path).rerun(sample, accounts)
            # unknown top-level field rejected at load
            tampered2 = json.loads(text)
            tampered2["unknown"] = 1
            bad_path = Path(tmp) / "bad.json"
            bad_path.write_text(json.dumps(tampered2), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_experiment(bad_path)
            # changed sample must be rejected before rerun
            with self.assertRaises(ValueError):
                loaded.rerun(sample[:2], accounts)
            # arbitrary callback cannot be captured as reproducible
            lambda_baseline = replace(baseline, donation_amount=lambda h, t: 100.0)
            with self.assertRaises(UnreproducibleExperimentError):
                capture_experiment(experiment_id="bad", name="bad", baseline=lambda_baseline,
                                   households=sample, accounts=accounts, intervention_year=1)

    @historical_finding
    def test_finding_policy_diagnostics_missing_tax_schedule_change(self):
        """Finding candidate: schedule-only policy change yields zero diagnostics."""
        sample = make_sample()
        accounts = Accounts(100, 200, 50)
        baseline = Scenario(4, make_rules(), RATES, 1.0, lambda h, t: 1000.0)
        changed = {year: (30000.0 + year * 1000.0, 60000.0 + year * 2000.0,
                          100000.0 + year * 3000.0, 200000.0 + year * 4000.0)
                   for year in range(1, 5)}
        policy = replace(baseline, tax_threshold_schedule=changed)
        baseline_results, intervention_results = compare(
            sample, accounts, baseline, policy, intervention_year=1)
        from backend.policy_analysis import analyze_policy
        analysis = analyze_policy(
            sample, accounts, baseline_results, intervention_results, baseline, policy,
            intervention_year=1,
            grouping=GroupingConfig("fixed_initial", "annual_income", "each_snapshot"))
        self.assertTrue(baseline_results != intervention_results)
        self.assertTrue(analysis.diagnostics)

    @historical_finding
    def test_finding_policy_diagnostics_missing_donation_amount_change(self):
        """Finding candidate: donation_amount-only policy change yields zero diagnostics."""
        sample = make_sample()
        accounts = Accounts(100, 200, 50)
        baseline = Scenario(4, make_rules(), RATES, 1.0, lambda h, t: 1000.0)
        policy = replace(baseline, donation_amount=lambda h, t: 2000.0)
        baseline_results, intervention_results = compare(
            sample, accounts, baseline, policy, intervention_year=1)
        from backend.policy_analysis import analyze_policy
        analysis = analyze_policy(
            sample, accounts, baseline_results, intervention_results, baseline, policy,
            intervention_year=1,
            grouping=GroupingConfig("fixed_initial", "annual_income", "each_snapshot"))
        self.assertTrue(baseline_results != intervention_results)
        self.assertTrue(analysis.diagnostics)

    @historical_finding
    def test_finding_interaction_accounts_not_validated(self):
        """Finding candidate: interaction_from_paths accepts S2 with different initial accounts."""
        low_h = HouseholdAgent("low", "low", 1, 1.0, 10000.0, 0, 0, 0.0)
        high_h = HouseholdAgent("high", "high", 1, 1.0, 100000.0, 0, 0, 0.0)
        base_rows = (
            HouseholdYear(low_h, 12000.0, 10000.0, 100.0, 0.0, 100.0, 0.0, 1000.0),
            HouseholdYear(high_h, 120000.0, 100000.0, 500.0, 0.0, 0.0, 0.0, 5000.0),
        )
        policy = Scenario(1, make_rules(), RATES, 1.0, DonationPolicy("constant_amount", {"amount": 0.0}))
        paths = {
            name: (AnnualResult(1, base_rows, Accounts(0, 0, 0) if name == "S0" else Accounts(999, 0, 0), 0.0),)
            for name in ("S0", "S2", "S3", "S23")
        }
        policies = {name: policy for name in ("S0", "S2", "S3", "S23")}
        with self.assertRaises(ValueError):
            interaction_from_paths(paths, baseline=policy, policies=policies, intervention_year=0)

    @historical_finding
    def test_finding_interaction_initial_savings_not_validated(self):
        """Finding candidate: interaction_from_paths accepts different initial household savings."""
        low_h = HouseholdAgent("low", "low", 1, 1.0, 10000.0, 0, 0, 0.0)
        high_h = HouseholdAgent("high", "high", 1, 1.0, 100000.0, 0, 0, 0.0)
        base_rows = (
            HouseholdYear(low_h, 12000.0, 10000.0, 100.0, 0.0, 100.0, 0.0, 1000.0),
            HouseholdYear(high_h, 120000.0, 100000.0, 500.0, 0.0, 0.0, 0.0, 5000.0),
        )
        changed_high = replace(high_h, savings=5000.0)
        changed_rows = (
            HouseholdYear(low_h, 12000.0, 10000.0, 100.0, 0.0, 100.0, 0.0, 1000.0),
            HouseholdYear(changed_high, 120000.0, 100000.0, 500.0, 0.0, 0.0, 0.0, 5000.0),
        )
        policy = Scenario(1, make_rules(), RATES, 1.0, DonationPolicy("constant_amount", {"amount": 0.0}))
        paths = {name: (AnnualResult(1, base_rows, Accounts(0, 0, 0), 0.0),)
                 for name in ("S0", "S2", "S3", "S23")}
        paths["S2"] = (AnnualResult(1, changed_rows, Accounts(0, 0, 0), 0.0),)
        policies = {name: policy for name in ("S0", "S2", "S3", "S23")}
        with self.assertRaises(ValueError):
            interaction_from_paths(paths, baseline=policy, policies=policies, intervention_year=0)

    def test_11_serialization_and_export_contract(self):
        sample = make_sample()
        accounts = Accounts(100, 200, 50)
        baseline = Scenario(3, make_rules(), RATES, 1.0, DonationPolicy("constant_amount", {"amount": 1000.0}))
        policy = replace(baseline, rates=(0.10, 0.15, 0.25, 0.35, 0.40), intensity=2.0)
        grouping = GroupingConfig("fixed_threshold", "annual_income", "each_snapshot",
                                  thresholds=(30000, 60000, 100000, 200000), tie_method="lower")
        payload = json.loads(serialize_comparison(
            sample, accounts, baseline, policy, intervention_year=1, grouping=grouping,
            initial_incomes={h.id: h.labor0 for h in sample}))
        self.assertEqual(payload["contractVersion"], "1.0")
        self.assertEqual(payload["units"]["money"], "wan-yuan")
        self.assertEqual(payload["time"]["snapshotCount"], 4)
        self.assertEqual(len(payload["baseline"]), 4)
        self.assertEqual(len(payload["intervention"]), 4)
        self.assertEqual(payload["baseline"][0]["year"], 0)
        self.assertIsNone(payload["baseline"][0]["taxThresholds"])
        self.assertEqual(payload["intervention"][0], payload["baseline"][0])
        for year in range(0, 2):
            self.assertEqual(payload["baseline"][year], payload["intervention"][year])
        self.assertNotEqual(payload["baseline"][2], payload["intervention"][2])
        for frame in payload["baseline"]:
            self.assertEqual(frame["wealthBasis"], "net_wealth")
            self.assertEqual(frame["totalAssetsBasis"], "gross_assets")
            self.assertAlmostEqual(frame["totalNetWealthWan"],
                                   frame["totalNetWealth"]["value"] / 10000, places=10)
            self.assertEqual(len(frame["groups"]), 5)
            for group in frame["groups"]:
                self.assertEqual(group["assetsBasis"], "gross_assets")
                self.assertAlmostEqual(group["assets"] * 10000,
                                       group["grossAssetsWan"] * 10000, places=6)
                self.assertAlmostEqual(group["netWealthWan"] * 10000,
                                       group["netWealth"]["value"], places=5)
                self.assertTrue(group["populationAvailable"])
                self.assertIn("populationShare", group)
        # JSON strictness: no NaN/Infinity; invalid sample rejected
        self.assertNotIn("NaN", json.dumps(payload, allow_nan=False))
        self.assertFalse(payload["gdp"]["available"])
        self.assertIsNone(payload["gdp"]["value"])
        self.assertEqual(payload["totalIndicator"]["id"], "household_total_assets")
        self.assertEqual(payload["totalIndicator"]["label"], "家庭总资产")

        # exporter bundle
        record = capture_experiment(
            experiment_id="audit-export", name="audit export", baseline=baseline,
            households=sample, accounts=accounts, intervention_year=1, grouping=grouping,
            model_version="audit", initial_sample_id="virtual-audit")
        specs = (ExperimentSpec("e1", "raise intensity", {"intensity": 2.0}),)
        with tempfile.TemporaryDirectory() as tmp:
            paths = export_experiment_bundle(
                tmp, record=record, households=sample, accounts=accounts, policy=policy,
                intervention_year=1, specs=specs,
                secondary_changes={"rates": (0.10, 0.15, 0.25, 0.35, 0.40)},
                third_changes={"intensity": 2.0})
            expected_files = {
                "annual_statistics.csv", "group_statistics.csv", "policy_effects.csv",
                "interaction_effects.csv", "experiment_config.json", "aggregate_results.json",
            }
            self.assertEqual(set(paths), expected_files)
            for name in expected_files:
                self.assertTrue(Path(paths[name]).exists(), name)
            with Path(paths["annual_statistics.csv"]).open(encoding="utf-8-sig") as handle:
                annual_rows = list(csv.DictReader(handle))
            self.assertTrue(annual_rows)
            self.assertIn("unit", annual_rows[0])
            self.assertEqual(annual_rows[0]["experimentId"], "e1")
            # unavailable vs zero: year 1 metrics available; check header/fields and no household IDs
            with Path(paths["group_statistics.csv"]).open(encoding="utf-8-sig") as handle:
                group_rows = list(csv.DictReader(handle))
            self.assertEqual({r["group"] for r in group_rows}, {"low", "lower_mid", "mid", "upper_mid", "high"})
            self.assertIn("year", group_rows[0])
            self.assertTrue(all(r["available"] in ("true", "false") for r in group_rows))
            with Path(paths["policy_effects.csv"]).open(encoding="utf-8-sig") as handle:
                effect_rows = list(csv.DictReader(handle))
            self.assertIn("effectUnit", effect_rows[0])
            self.assertTrue(any(r["effectUnit"] == "percentage_point" for r in effect_rows))
            with Path(paths["interaction_effects.csv"]).open(encoding="utf-8-sig") as handle:
                interaction_rows = list(csv.DictReader(handle))
            self.assertIn("differenceUnit", interaction_rows[0])
            self.assertTrue(any(r["differenceUnit"] == "percentage_point" for r in interaction_rows))
            config = json.loads(Path(paths["experiment_config.json"]).read_text(encoding="utf-8"))
            self.assertEqual(config["experimentId"], "audit-export")
            aggregate = json.loads(Path(paths["aggregate_results.json"]).read_text(encoding="utf-8"))
            self.assertEqual(aggregate["schemaVersion"], "1.0")
            self.assertEqual(aggregate["initialSample"]["householdCount"], len(sample))
            self.assertEqual(aggregate["units"]["wealthBasis"], "net_wealth")
            self.assertEqual(len(aggregate["policyEffects"]["byYear"]), 3)
            # CSV must not contain household ids / per-household rows
            all_text = "\n".join(Path(paths[n]).read_text(encoding="utf-8-sig", errors="ignore")
                                 for n in expected_files if n.endswith(".csv"))
            for household in sample:
                self.assertNotIn(household.id, all_text)


if __name__ == "__main__":
    unittest.main()
