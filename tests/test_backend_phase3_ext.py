"""第三阶段扩展能力测试（任务 7–14）。

夹具为虚拟测试样本，不代表现实家庭分布或老师确认参数。
"""

import unittest
from dataclasses import replace

from backend.consumption import PENDING_MODES, ConsumptionPolicy
from backend.grouping import GroupingConfig, assign_groups, build_group_history
from backend.serialization import build_comparison_payload
from backend.simulation import (
    Accounts,
    HouseholdAgent,
    Rules,
    Scenario,
    compare,
    simulate,
)
from reference.model import GROUPS, tax as reference_tax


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


class ThresholdScheduleTests(Phase3ExtBase):
    def test_tax_threshold_schedule_requires_complete_valid_coverage(self):
        fixed = self.scenario(5)
        complete = {year: self.thresholds for year in range(1, 6)}
        # 完整覆盖可用
        simulate(self.households, self.accounts, replace(fixed, tax_threshold_schedule=complete))
        missing = {year: self.thresholds for year in range(1, 5)}
        with self.assertRaisesRegex(ValueError, "missing=5"):
            simulate(self.households, self.accounts, replace(fixed, tax_threshold_schedule=missing))
        extra = {year: self.thresholds for year in range(1, 7)}
        with self.assertRaisesRegex(ValueError, "extra=6"):
            simulate(self.households, self.accounts, replace(fixed, tax_threshold_schedule=extra))
        bad_values = [
            (30, 60, 100, 100),          # 非严格递增
            (30, 60, 100),               # 数量不足
            (30, 60, 100, 200, 300),     # 数量过多
            (0, 60, 100, 200),           # 首个门槛非正
            (30, 60, float("nan"), 200),  # 非有限
            (30, 60, float("inf"), 200),
            (30, 60, 100, "200"),        # 非法类型
            (30, 60, 100, True),         # bool
        ]
        for thresholds in bad_values:
            with self.subTest(thresholds=thresholds):
                schedule = {year: thresholds for year in range(1, 6)}
                with self.assertRaises(ValueError):
                    simulate(self.households, self.accounts,
                             replace(fixed, tax_threshold_schedule=schedule))
        with self.assertRaisesRegex(ValueError, "duplicate"):
            simulate(self.households, self.accounts,
                     replace(fixed, tax_threshold_schedule=((1, self.thresholds), (1, self.thresholds))))
        with self.assertRaisesRegex(ValueError, "five_bracket"):
            simulate(self.households, self.accounts,
                     replace(self.scenario(2), rules=replace(self.rules, tax_schedule="no_redistribution"),
                             rates=(0, 0, 0, 0, 0),
                             tax_threshold_schedule={1: self.thresholds, 2: self.thresholds}))

    def test_fixed_thresholds_equal_constant_series(self):
        fixed = self.scenario(10, intensity=.5)
        series = replace(fixed, tax_threshold_schedule={year: self.thresholds for year in range(1, 11)})
        self.assertEqual(
            simulate(self.households, self.accounts, fixed),
            simulate(self.households, self.accounts, series),
        )
        policy_fixed = self.scenario(10, rates=(.10, .15, .25, .35, .40), intensity=.5)
        policy_series = replace(
            policy_fixed, tax_threshold_schedule={year: self.thresholds for year in range(1, 11)})
        self.assertEqual(
            compare(self.households, self.accounts, fixed, policy_fixed, intervention_year=3),
            compare(self.households, self.accounts, series, policy_series, intervention_year=3),
        )

    def test_each_year_uses_its_own_tax_thresholds(self):
        schedule = {1: self.thresholds, 2: (1000, 2000, 3000, 4000), 3: self.thresholds}
        series = replace(self.scenario(3), tax_threshold_schedule=schedule)
        path = simulate(self.households, self.accounts, series)
        fixed = simulate(self.households, self.accounts, self.scenario(3))
        self.assertEqual(path[0], fixed[0])
        # 第 2 年所有收入低于首个门槛 1000，只按第一档 5% 计税
        for row in path[1].households:
            self.assertAlmostEqual(row.tax, 0.05 * max(0.0, row.income - row.donation))
        for row in path[2].households:
            expected = reference_tax(max(0.0, row.income - row.donation), self.rates, self.thresholds)
            self.assertAlmostEqual(row.tax, expected)
        # 内部 _audit_flows 使用同年税档；若用错年份会抛 ArithmeticError
        self.assertEqual([result.year for result in path], [1, 2, 3])

    def test_policy_schedule_switches_at_intervention_year(self):
        baseline = self.scenario(5)
        policy = replace(
            self.scenario(5),
            tax_threshold_schedule={year: (1000, 2000, 3000, 4000) for year in range(1, 6)},
        )
        base, changed = compare(
            self.households, self.accounts, baseline, policy, intervention_year=2)
        self.assertEqual(base[:2], changed[:2])
        for row in changed[2].households:
            self.assertAlmostEqual(row.tax, 0.05 * max(0.0, row.income - row.donation))
        self.assertLess(changed[2].households[0].tax, base[2].households[0].tax)

    def test_income_threshold_schedule_by_year_and_recorded(self):
        schedule = {
            0: (1000, 2000, 3000, 4000),
            1: (1, 2, 3, 4),
            2: (1000, 2000, 3000, 4000),
        }
        config = GroupingConfig(
            "fixed_threshold", "annual_income", "each_snapshot",
            threshold_schedule=schedule, tie_method="lower",
        )
        results = simulate(self.households, self.accounts, self.scenario(2))
        history = build_group_history(
            self.households, results, config,
            initial_incomes={household.id: household.labor0 for household in self.households},
        )
        self.assertEqual(history[0].thresholds, (1000.0, 2000.0, 3000.0, 4000.0))
        self.assertTrue(all(group == "low" for group in history[0].current_by_id.values()))
        self.assertEqual(history[1].thresholds, (1.0, 2.0, 3.0, 4.0))
        self.assertTrue(all(group == "high" for group in history[1].current_by_id.values()))
        self.assertEqual(history[2].thresholds, (1000.0, 2000.0, 3000.0, 4000.0))

    def test_fixed_and_equal_schedule_group_histories_identical(self):
        fixed = GroupingConfig(
            "fixed_threshold", "annual_income", "each_snapshot",
            thresholds=(5, 10, 20, 40), tie_method="lower",
        )
        schedule = {year: (5, 10, 20, 40) for year in range(0, 6)}
        series = GroupingConfig(
            "fixed_threshold", "annual_income", "each_snapshot",
            threshold_schedule=schedule, tie_method="lower",
        )
        results = simulate(self.households, self.accounts, self.scenario(5))
        incomes = {household.id: household.labor0 for household in self.households}
        self.assertEqual(
            build_group_history(self.households, results, fixed, initial_incomes=incomes),
            build_group_history(self.households, results, series, initial_incomes=incomes),
        )

    def test_income_schedule_missing_or_invalid_rejected(self):
        schedule = {1: (1, 2, 3, 4), 2: (1, 2, 3, 4), 3: (1, 2, 3, 4), 4: (1, 2, 3, 4), 5: (1, 2, 3, 4)}
        missing_initial = GroupingConfig(
            "fixed_threshold", "annual_income", "each_snapshot",
            threshold_schedule=schedule, tie_method="lower",
        )
        results = simulate(self.households, self.accounts, self.scenario(5))
        incomes = {household.id: household.labor0 for household in self.households}
        with self.assertRaisesRegex(ValueError, "missing=0"):
            build_group_history(self.households, results, missing_initial, initial_incomes=incomes)
        with self.assertRaisesRegex(ValueError, "snapshot year"):
            assign_groups(self.households, incomes, missing_initial)
        with self.assertRaisesRegex(ValueError, "missing income thresholds for year 9"):
            assign_groups(self.households, incomes, missing_initial, year=9)
        for bad in [(1, 2, 3, 3), (1, 2, 3), (1, 2, float("nan"), 4), (1, 2, 3, "4")]:
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    GroupingConfig(
                        "fixed_threshold", "annual_income", "each_snapshot",
                        threshold_schedule={year: bad for year in range(0, 6)}, tie_method="lower",
                    ).check()
        with self.assertRaises(ValueError):
            GroupingConfig(
                "fixed_threshold", "annual_income", "each_snapshot",
                thresholds=(5, 10, 20, 40), threshold_schedule={0: (5, 10, 20, 40)},
                tie_method="lower",
            ).check()
        with self.assertRaises(ValueError):
            GroupingConfig(
                "fixed_initial", "annual_income", "each_snapshot",
                threshold_schedule={0: (5, 10, 20, 40)},
            ).check()

    def test_tax_schedule_change_does_not_change_eligibility(self):
        fixed = simulate(self.households, self.accounts, self.scenario(2))
        changed = simulate(
            self.households, self.accounts,
            replace(self.scenario(2),
                    tax_threshold_schedule={year: (1000, 2000, 3000, 4000) for year in range(1, 3)}),
        )
        low_fixed = fixed[0].households[0]
        low_changed = changed[0].households[0]
        # 社保受益资格仍按初始低收入组；两次都是低组家庭获得给付
        self.assertGreater(low_fixed.medical, 0)
        self.assertGreater(low_changed.medical, 0)
        self.assertEqual(low_fixed.household.group, "low")
        self.assertEqual(low_changed.household.group, "low")

    def test_serialization_records_actual_thresholds_per_year(self):
        baseline = self.scenario(50)
        policy = replace(
            self.scenario(50),
            tax_threshold_schedule={year: (1000, 2000, 3000, 4000) for year in range(1, 51)},
        )
        grouping = GroupingConfig("fixed_initial", "annual_income", "each_snapshot")
        payload = build_comparison_payload(
            self.households, self.accounts, baseline, policy,
            intervention_year=15, grouping=grouping,
        )
        self.assertIsNone(payload["baseline"][0]["taxThresholds"])
        self.assertEqual(payload["baseline"][1]["taxThresholds"], [30.0, 60.0, 100.0, 200.0])
        self.assertEqual(payload["intervention"][15]["taxThresholds"], [30.0, 60.0, 100.0, 200.0])
        self.assertEqual(payload["intervention"][16]["taxThresholds"], [1000.0, 2000.0, 3000.0, 4000.0])
        self.assertEqual(payload["baseline"][1]["grouping"]["thresholds"], None)
