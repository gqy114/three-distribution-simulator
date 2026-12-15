import unittest
from dataclasses import replace

from backend.formulas import five_bracket_tax, deduction_saving, initial_debt
from backend.simulation import Accounts, HouseholdAgent, Rules, Scenario, compare, simulate


class BackendTests(unittest.TestCase):
    bounds = (10, 20, 30, 40)
    rates = (.05, .10, .20, .30, .35)

    def setUp(self):
        self.rules = Rules(self.bounds, "net", 0, "primary_income", "same_year_no_carry",
                           "cash_equal_carry", "reserve", .4, "fixed_initial_groups",
                           "liquid_before_deduction", "liquid_only_fixed_debt")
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
