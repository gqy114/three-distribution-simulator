import unittest
from unittest.mock import Mock, patch
from reference import model as reference
from backend.simulation import _audit_flows
from dataclasses import replace

from backend.formulas import five_bracket_tax, deduction_saving, initial_debt
from backend.simulation import Accounts, HouseholdAgent, Rules, Scenario, compare, simulate


class BackendTests(unittest.TestCase):
    bounds = (10, 20, 30, 40)
    rates = (.05, .10, .20, .30, .35)

    def setUp(self):
        self.rules = Rules(
            thresholds=self.bounds, wealth_basis="net", debt_half_width=0,
            tax_schedule="five_bracket", tax_base="primary_income",
            deduction="same_year_no_carry", medical_standard=1500,
            medical_scope="low", medical_surplus="carry", charity="reserve",
            spending_fraction=.4, donation_funding="liquid_before_deduction")
        self.scenario = Scenario(3, self.rules, self.rates, 0, lambda h, t: 10 + t)
        self.sample = (HouseholdAgent("a", "high", 3, 2, 50, 100, 100, 0),
                       HouseholdAgent("b", "low", 1, 3, 10, 20, 5, 0))
        self.accounts = Accounts(0, 0, 0)

    def test_brackets_and_saving(self):
        for x, expected in zip(self.bounds, (.5, 1.5, 3.5, 6.5)):
            self.assertAlmostEqual(five_bracket_tax(x, self.bounds), expected)
        self.assertAlmostEqual(deduction_saving(45, 40, self.bounds), 8)
        self.assertAlmostEqual(deduction_saving(45, 60, self.bounds), 8.25)
        with self.assertRaises(ValueError):
            five_bracket_tax(100, self.bounds, (0, .01, .2, .3, .35))

    def test_each_household_debt(self):
        for group in ("lower_mid", "mid", "upper_mid"):
            self.assertAlmostEqual(initial_debt(group, 100, epsilon=.01, half_width=.02), 31)
            with self.assertRaises(ValueError):
                initial_debt(group, 100, epsilon=.03, half_width=.02)
        for group in ("low", "high"):
            self.assertEqual(initial_debt(group, 100, epsilon=0, half_width=0), 0)
        self.assertEqual(initial_debt("mid", 0, epsilon=0, half_width=0), 0)

    def test_incomplete_configuration(self):
        for key in vars(self.rules):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                simulate(self.sample, self.accounts,
                         replace(self.scenario, rules=replace(self.rules, **{key: None})))

    def test_intervention_and_weighted_accounts(self):
        policy = replace(self.scenario, intensity=1, rules=replace(self.rules, charity="cash_equal_low"))
        base, alternative = compare(self.sample, self.accounts, self.scenario, policy, intervention_year=1)
        self.assertEqual(base[0], alternative[0])
        self.assertEqual(base[1].households[0].donation, 0)
        self.assertEqual(alternative[1].households[0].donation, 11)
        self.assertAlmostEqual(alternative[1].households[1].charity * 3, 22)
        for path in (base, alternative):
            previous = sum(h.weight * (h.savings + h.fixed_assets) for h in self.sample)
            for result in path:
                closing = result.accounts.total + sum(r.household.weight * r.wealth for r in result.households)
                net = sum(r.household.weight * (r.income - r.consumption) for r in result.households)
                self.assertAlmostEqual(closing - previous, net)
                self.assertAlmostEqual(result.balance_error, 0)
                self.assertEqual(result.weighted_population, 9)
                previous = closing
        self.assertAlmostEqual(base[1].households[0].income, 50*1.05 + .02*base[0].households[0].wealth)

    def test_intervention_snapshot_boundaries(self):
        baseline = replace(self.scenario, years=50)
        policy = replace(baseline, intensity=1)
        for start in (0, 15, 50):
            with self.subTest(start=start):
                base, changed = compare(self.sample, self.accounts, baseline, policy,
                                        intervention_year=start)
                self.assertEqual(base[:start], changed[:start])
                self.assertEqual(len(changed), 50)
                if start < 50:
                    self.assertEqual(changed[start].year, start + 1)
                    self.assertGreater(changed[start].households[0].donation, 0)

    def test_no_recipients_carry_both_balances(self):
        policy = replace(self.scenario, years=1, intensity=1,
                         rules=replace(self.rules, charity="cash_equal_low"))
        result, = simulate(self.sample[:1], Accounts(10, 0, 20), policy)
        row, = result.households
        self.assertAlmostEqual(result.accounts.medical, 10 + .1 * row.tax * row.household.weight)
        self.assertAlmostEqual(result.accounts.charity, 20 + row.donation * row.household.weight)
        self.assertEqual(row.charity + row.medical, 0)

    def test_net_basis_counts_debt_once(self):
        middle = replace(self.sample[0], group="mid")
        first, second, _ = simulate([middle], self.accounts, self.scenario)
        row, = first.households
        self.assertAlmostEqual(row.income, 50 + .02 * (100 + 100 - 30))
        self.assertAlmostEqual(row.wealth, row.household.savings + 100 - 30)
        self.assertAlmostEqual(second.households[0].income, 50 * 1.05 + .02 * row.wealth)

    def no_redistribution(self, years):
        rules = Rules(tax_schedule="no_redistribution", wealth_basis="net",
                      debt_half_width=0, spending_fraction=.4)
        return Scenario(years, rules, (0,) * 5, 0, Mock(side_effect=AssertionError))

    def test_no_redistribution_freezes_accounts(self):
        scenario = self.no_redistribution(50)
        for opening in (self.accounts, Accounts(10, 20, 30)):
            path = simulate(self.sample, opening, scenario)
            self.assertEqual(len(path), 50)
            for result in path:
                self.assertEqual(result.accounts, opening)
                self.assertAlmostEqual(result.balance_error, 0)
                for r in result.households:
                    self.assertEqual((r.tax, r.donation, r.medical, r.charity), (0,) * 4)
        scenario.donation_amount.assert_not_called()
        for bad in (replace(scenario, intensity=1), replace(scenario, rates=self.rates),
                    replace(self.scenario, rates=(0,) * 5),
                    replace(self.scenario, rates=(.05, .10, .20, .30, .401))):
            with self.assertRaises(ValueError):
                simulate(self.sample, self.accounts, bad)

    def test_frontend_first_affected_snapshot(self):
        baseline = replace(self.scenario, years=50)
        policy = replace(baseline, rates=(.04, *self.rates[1:]))
        for display, first in ((0, 1), (15, 15), (50, 50)):
            with self.subTest(display=display):
                start = max(0, display - 1)
                base, changed = compare(self.sample, self.accounts, baseline, policy,
                                        intervention_year=start)
                self.assertEqual(base[:start], changed[:start])
                self.assertEqual(changed[start].year, first)
                self.assertLess(changed[start].households[0].tax, base[start].households[0].tax)

    def test_compare_rejects_sensitivity_baseline(self):
        for years in (0, 3):
            with self.subTest(years=years), self.assertRaisesRegex(ValueError, "five_bracket"):
                compare(self.sample, self.accounts, self.no_redistribution(years),
                        replace(self.scenario, years=years), intervention_year=0)

    def test_compare_rejects_nonstandard_baseline_benefit(self):
        for amount in (0, 2000, 3000):
            rules = replace(self.rules, medical_standard=amount)
            with self.subTest(amount=amount), self.assertRaisesRegex(ValueError, "1500"):
                compare(self.sample, self.accounts, replace(self.scenario, rules=rules),
                        self.scenario, intervention_year=1)

    def test_donation_can_reduce_savings_and_wealth(self):
        policy = replace(self.scenario, years=1, intensity=1, donation_amount=lambda h, t: 200)
        result, = simulate(self.sample, self.accounts, policy)
        donor = result.households[0]
        self.assertAlmostEqual(donor.donation, 142.6)
        self.assertAlmostEqual(donor.household.savings, 11.4)
        self.assertAlmostEqual(donor.wealth, 111.4)
        self.assertAlmostEqual(result.balance_error, 0)

    def test_independent_ledger_checks(self):
        policy = replace(self.scenario, years=1, intensity=1)
        result, = simulate(self.sample, self.accounts, policy)
        for account, message in (("government", "weighted tax"), ("charity", "weighted donation")):
            wrong = replace(result.accounts, **{account: getattr(result.accounts, account) + 1})
            with self.assertRaisesRegex(ArithmeticError, message):
                _audit_flows(result.households, self.accounts, wrong, policy)
        with patch("backend.simulation.five_bracket_tax", return_value=0):
            with self.assertRaisesRegex(ArithmeticError, "household tax"):
                simulate(self.sample, self.accounts, policy)

    def test_medical_budget_and_surplus(self):
        for mode in ("carry", "redistribute_low"):
            rules = replace(self.rules, medical_surplus=mode)
            scenario = replace(self.scenario, years=1, rules=rules)
            for opening in (0, 6000):
                result, = simulate(self.sample, Accounts(opening, 0, 0), scenario)
                high, low = result.households
                budget = opening + .1 * (2 * high.tax + 3 * low.tax)
                paid = min(budget, 4500) if mode == "carry" else budget
                self.assertEqual(high.medical, 0)
                self.assertAlmostEqual(low.medical * 3, paid)
                self.assertAlmostEqual(result.accounts.medical, budget - paid)
            empty, = simulate(self.sample[:1], Accounts(6000, 0, 0), scenario)
            self.assertAlmostEqual(empty.accounts.medical, 6000 + .2 * empty.households[0].tax)
        for value in (-1, float("nan"), float("inf")):
            with self.assertRaisesRegex(ValueError, "medical standard"):
                replace(self.rules, medical_standard=value).check()
        for key, value in (("medical_scope", "all"), ("medical_surplus", "discard")):
            with self.assertRaisesRegex(ValueError, key):
                replace(self.rules, **{key: value}).check()

    def test_reference_tax_and_debt(self):
        for income in (0, *self.bounds, 54):
            self.assertAlmostEqual(five_bracket_tax(income, self.bounds, self.rates),
                                   reference.tax(income, self.rates, self.bounds))
        for group in ("low", "lower_mid", "mid", "upper_mid", "high"):
            epsilon = 0 if group in ("low", "high") else .01
            self.assertAlmostEqual(initial_debt(group, 100, epsilon=epsilon, half_width=.02),
                                   reference.debt_for(group, 100, epsilon=epsilon, delta=.02))
        policy = replace(self.scenario, years=1, intensity=1, donation_amount=lambda h, t: 50)
        result, = simulate(self.sample, self.accounts, policy)
        donor = result.households[0]
        self.assertEqual(donor.donation, 50)
        self.assertAlmostEqual(donor.tax, reference.tax(54 - 50, self.rates, self.bounds))

    def test_nonfinite_epsilon(self):
        for epsilon in (float("nan"), float("inf"), -float("inf")):
            with self.assertRaises(ValueError):
                initial_debt("low", 0, epsilon=epsilon, half_width=0)

    def test_zero_years(self):
        scenario = replace(self.scenario, years=0, donation_amount=Mock(side_effect=AssertionError))
        self.assertEqual(simulate(self.sample, self.accounts, scenario), ())
        self.assertEqual(compare(self.sample, self.accounts, scenario, scenario,
                                 intervention_year=0), ((), ()))
        scenario.donation_amount.assert_not_called()

    def test_medical_standard_is_policy_lever(self):
        # A4：基准情景用 1500，政策干预情景可覆盖（如 2000），两者只差 rules 里的这一个值。
        baseline = replace(self.scenario, years=1, intensity=0)
        policy = replace(baseline, rules=replace(self.rules, medical_standard=2000))
        base, changed = compare(self.sample, Accounts(100000, 0, 0), baseline, policy,
                                intervention_year=0)
        for result, expected in ((base, 1500), (changed, 2000)):
            low = result[0].households[1]
            self.assertAlmostEqual(low.medical, expected)

    def test_policy_scenario_switches_rules_at_intervention(self):
        # 基准情景维持 1500 不变；政策干预情景自第 15 个年末快照起改为 3000。
        baseline = replace(self.scenario, years=20)
        policy = replace(baseline, rules=replace(self.rules, medical_standard=3000))
        base, changed = compare(self.sample, Accounts(100000, 0, 0), baseline, policy,
                                intervention_year=14)
        self.assertEqual(base[:14], changed[:14])
        self.assertAlmostEqual(changed[13].households[1].medical, 1500)
        self.assertAlmostEqual(base[14].households[1].medical, 1500)
        self.assertAlmostEqual(changed[14].households[1].medical, 3000)
        self.assertEqual(changed[14].year, 15)
