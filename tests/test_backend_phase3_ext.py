"""第三阶段扩展能力测试（任务 7–14）。

夹具为虚拟测试样本，不代表现实家庭分布或老师确认参数。
"""

import unittest
from dataclasses import replace

from backend.consumption import PENDING_MODES, ConsumptionPolicy
from backend.grouping import GroupingConfig, build_group_history
from backend.simulation import (
    Accounts,
    HouseholdAgent,
    Rules,
    Scenario,
    compare,
    simulate,
)
from reference.model import GROUPS


class Phase3ExtBase(unittest.TestCase):
    thresholds = (30, 60, 100, 200)
    rates = (.05, .10, .20, .30, .35)

    def setUp(self):
        self.households = (
            HouseholdAgent("h1", "low", 1, 2, 10, 100, 50, 0),
            HouseholdAgent("h2", "lower_mid", 2, 1.5, 25, 300, 100, 0),
            HouseholdAgent("h3", "mid", 3, 1, 50, 500, 300, 0),
            HouseholdAgent("h4", "upper_mid", 2, .5, 90, 800, 400, 0),
            HouseholdAgent("h5", "high", 4, 1, 150, 2000, 1000, 0),
        )
        self.rules = Rules(
            thresholds=self.thresholds,
            wealth_basis="net",
            debt_half_width=0,
            tax_base="primary_income",
            deduction="same_year_no_carry",
            tax_schedule="five_bracket",
            medical_standard=1500,
            medical_scope="low",
            medical_surplus="carry",
            charity="cash_equal_low",
            spending_fraction=.4,
            donation_funding="liquid_before_deduction",
        )
        self.accounts = Accounts(10000, 2000, 500)
        self.donate = lambda _household, _year: 20

    def scenario(self, years=1, rules=None, rates=None, intensity=0):
        return Scenario(
            years,
            self.rules if rules is None else rules,
            self.rates if rates is None else rates,
            intensity,
            self.donate,
        )


class ConsumptionPolicyTests(Phase3ExtBase):
    def group_policy(self, fractions):
        return ConsumptionPolicy("group_fraction", fractions=fractions)

    def test_equal_group_fractions_match_legacy_uniform_result(self):
        fractions = {group: .4 for group in GROUPS}
        legacy = self.scenario(50, self.rules, intensity=.5)
        group = self.scenario(
            50,
            replace(self.rules, spending_fraction=self.group_policy(fractions)),
            intensity=.5,
        )
        uniform_policy = self.scenario(
            50,
            replace(self.rules, spending_fraction=ConsumptionPolicy("uniform_fraction", fraction=.4)),
            intensity=.5,
        )
        base_legacy, alt_legacy = compare(
            self.households, self.accounts, legacy,
            self.scenario(50, self.rules, rates=(.10, .15, .25, .35, .40), intensity=.5),
            intervention_year=10,
        )
        base_group, alt_group = compare(
            self.households, self.accounts, group,
            self.scenario(50, replace(self.rules, spending_fraction=self.group_policy(fractions)),
                          rates=(.10, .15, .25, .35, .40), intensity=.5),
            intervention_year=10,
        )
        self.assertEqual(base_legacy, base_group)
        self.assertEqual(alt_legacy, alt_group)
        self.assertEqual(simulate(self.households, self.accounts, uniform_policy),
                         simulate(self.households, self.accounts, legacy))

    def test_group_fractions_apply_by_initial_group(self):
        fractions = {"low": .9, "lower_mid": .6, "mid": .4, "upper_mid": .2, "high": .1}
        rules = replace(self.rules, spending_fraction=self.group_policy(fractions))
        result, = simulate(self.households, self.accounts, self.scenario(1, rules))
        uniform, = simulate(self.households, self.accounts, self.scenario(1, self.rules))
        for index, group in enumerate(GROUPS):
            row = result.households[index]
            resources = row.income - row.tax - row.donation + row.medical + row.charity
            self.assertAlmostEqual(row.consumption, fractions[group] * max(0, resources))
            self.assertAlmostEqual(
                row.household.savings,
                self.households[index].savings + resources - row.consumption,
            )
        self.assertAlmostEqual(result.balance_error, 0)
        self.assertGreater(result.households[0].consumption, uniform.households[0].consumption)
        self.assertLess(result.households[4].consumption, uniform.households[4].consumption)
        self.assertAlmostEqual(result.households[2].consumption, uniform.households[2].consumption)

    def test_group_fraction_invalid_configurations(self):
        base = {"low": .9, "lower_mid": .6, "mid": .4, "upper_mid": .2, "high": .1}
        missing = dict(base)
        missing.pop("mid")
        extra = dict(base)
        extra["middle"] = .3
        cases = [
            ("missing group", missing),
            ("extra group", extra),
            ("out of range high", {**base, "low": 1.2}),
            ("out of range low", {**base, "high": -.1}),
            ("nan", {**base, "mid": float("nan")}),
            ("inf", {**base, "mid": float("inf")}),
            ("bool", {**base, "mid": True}),
            ("string", {**base, "mid": "0.4"}),
            ("none value", {**base, "mid": None}),
        ]
        for label, fractions in cases:
            with self.subTest(label=label):
                with self.assertRaises(ValueError):
                    self.group_policy(fractions)
        with self.assertRaises(ValueError):
            ConsumptionPolicy(
                "group_fraction",
                fractions=(("low", .2), ("low", .3), ("mid", .4), ("upper_mid", .2), ("high", .1), ("lower_mid", .6)),
            )

    def test_policy_mode_and_field_combinations_are_rejected(self):
        with self.assertRaises(ValueError):
            ConsumptionPolicy("uniform_fraction")
        with self.assertRaises(ValueError):
            ConsumptionPolicy("uniform_fraction", fraction=.4, fractions={"low": .4})
        with self.assertRaises(ValueError):
            ConsumptionPolicy("group_fraction", fraction=.4, fractions={group: .4 for group in GROUPS})
        with self.assertRaises(ValueError):
            ConsumptionPolicy("group_fraction")
        with self.assertRaises(ValueError):
            ConsumptionPolicy("progressive")
        with self.assertRaises(ValueError):
            ConsumptionPolicy("")
        with self.assertRaises(ValueError):
            ConsumptionPolicy(None)
        for pending in PENDING_MODES:
            with self.subTest(mode=pending):
                with self.assertRaisesRegex(ValueError, "teacher confirmation"):
                    ConsumptionPolicy(pending)

    def test_legacy_spending_fraction_validation_still_guards(self):
        for bad in (-0.1, 1.1, float("nan"), float("inf"), True, "0.4", None):
            with self.subTest(value=bad):
                with self.assertRaises(ValueError):
                    replace(self.rules, spending_fraction=bad).check()

    def test_statistical_regrouping_does_not_change_eligibility_or_consumption(self):
        # 统计层把所有家庭按收入阈值划入高收入组，但初始分组与政策资格不变。
        grouping = GroupingConfig(
            "fixed_threshold", "annual_income", "each_snapshot",
            thresholds=(1, 2, 3, 4), tie_method="lower",
        )
        fractions = {"low": .9, "lower_mid": .6, "mid": .4, "upper_mid": .2, "high": .1}
        rules = replace(self.rules, spending_fraction=self.group_policy(fractions))
        results = simulate(self.households, self.accounts, self.scenario(2, rules))
        history = build_group_history(
            self.households, results, grouping,
            initial_incomes={household.id: household.labor0 for household in self.households},
        )
        self.assertTrue(all(
            group == "high" for group in history[1].current_by_id.values()
        ))
        low = results[0].households[0]
        self.assertGreater(low.medical, 0)
        resources = low.income - low.tax - low.donation + low.medical + low.charity
        self.assertAlmostEqual(low.consumption, fractions["low"] * max(0, resources))
        self.assertEqual(low.household.group, "low")
        for result in results:
            self.assertAlmostEqual(result.balance_error, 0)


if __name__ == "__main__":
    unittest.main()
