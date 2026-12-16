"""第三阶段扩展能力测试（任务 7–14）。

夹具为虚拟测试样本，不代表现实家庭分布或老师确认参数。
"""

import csv
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from backend.consumption import PENDING_MODES, ConsumptionPolicy
from backend.grouping import GroupingConfig, assign_groups, build_group_history
from backend.inequality import compute_inequality, tax_saving, weighted_gini
from backend.experiment_store import (
    DonationPolicy,
    capture_experiment,
    load_experiment,
    save_experiment,
)
from backend.experiments import ExperimentSpec, run_experiments
from backend.exporters import (
    ANNUAL_FIELDS,
    EFFECT_FIELDS,
    GROUP_FIELDS,
    INTERACTION_FIELDS,
    export_experiment_bundle,
    write_experiment_config_json,
)
from backend.interaction_analysis import (
    analyze_interaction,
    build_interaction_scenarios,
    interaction_from_paths,
    interaction_paths,
)
from backend.serialization import build_comparison_payload
from backend.timing_analysis import compare_timing
from backend.simulation import (
    Accounts,
    AnnualResult,
    HouseholdAgent,
    HouseholdYear,
    Rules,
    Scenario,
    compare,
    policy_path,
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


class InequalityTests(Phase3ExtBase):
    def result_rows(self, rows, year=1):
        return AnnualResult(year, tuple(rows), Accounts(0, 0, 0), 0.0)

    def row(self, household, *, wealth=100.0, income=10.0, tax=0.0, donation=0.0,
            medical=0.0, charity=0.0, consumption=0.0):
        return HouseholdYear(household, wealth, income, tax, donation, medical, charity, consumption)

    def test_weighted_gini_equal_incomes_is_zero(self):
        g = weighted_gini([100, 100, 100], [1, 2, 3])
        self.assertTrue(g.available)
        self.assertAlmostEqual(g.value, 0.0)
        self.assertEqual(g.unit, "ratio")

    def test_weighted_gini_hand_computed_values(self):
        self.assertAlmostEqual(weighted_gini([10, 20, 30], [1, 1, 1]).value, 2 / 9)
        self.assertAlmostEqual(weighted_gini([0, 100], [1, 1]).value, 0.5)

    def test_weighted_gini_matches_expanded_sample(self):
        values = [5, 15, 25, 40]
        weights = [2, 1, 3, 1]
        expanded = [values[i] for i in range(len(values)) for _ in range(weights[i])]
        self.assertAlmostEqual(
            weighted_gini(values, weights).value,
            weighted_gini(expanded, [1] * len(expanded)).value,
        )

    def test_weighted_gini_invalid_or_unavailable_inputs(self):
        negative = weighted_gini([-5, 10], [1, 1])
        self.assertFalse(negative.available)
        self.assertIsNone(negative.value)
        self.assertIn("负", negative.reason)
        zero_total = weighted_gini([0, 0], [1, 1])
        self.assertFalse(zero_total.available)
        self.assertIn("非正", zero_total.reason)
        for values, weights in (
            ([1, 2], [1]),
            ([], []),
            ([1, float("nan")], [1, 1]),
            ([1, 2], [1, 0]),
            ([1, 2], [1, -1]),
            ([True, 2], [1, 1]),
            ([1, 2], [1, float("inf")]),
        ):
            with self.subTest(values=values, weights=weights):
                with self.assertRaises(ValueError):
                    weighted_gini(values, weights)

    def test_snapshot_metrics_match_manual_weighted_calculations(self):
        result, = simulate(self.households, self.accounts, self.scenario(1, intensity=.5))
        snapshot = compute_inequality(result, rates=self.rates, thresholds=self.thresholds)
        rows = result.households
        weights = [row.household.weight for row in rows]
        total_income = sum(w * row.income for w, row in zip(weights, rows))
        total_wealth = sum(w * row.wealth for w, row in zip(weights, rows))
        self.assertEqual(snapshot.wealth_basis, "net_wealth")
        self.assertEqual(snapshot.year, 1)
        self.assertAlmostEqual(sum(m.value for m in snapshot.income_share_by_group), 1.0)
        self.assertAlmostEqual(sum(m.value for m in snapshot.wealth_share_by_group), 1.0)
        for m in snapshot.income_share_by_group:
            self.assertGreaterEqual(m.value, 0.0)
        self.assertGreaterEqual(snapshot.income_gini_pretax.value, 0.0)
        self.assertLessEqual(snapshot.income_gini_pretax.value, 1.0)
        self.assertGreaterEqual(snapshot.wealth_gini.value, 0.0)
        self.assertLessEqual(snapshot.wealth_gini.value, 1.0)
        # 中等收入组家庭/人口占比
        mid_rows = [row for row in rows if row.household.group == "mid"]
        self.assertAlmostEqual(
            snapshot.middle_household_share.value,
            sum(row.household.weight for row in mid_rows) / sum(weights),
        )
        self.assertAlmostEqual(
            snapshot.middle_population_share.value,
            sum(row.household.weight * row.household.people for row in mid_rows)
            / sum(row.household.weight * row.household.people for row in rows),
        )
        # 组有效税率 = 组税额 / 组初次分配收入
        for index, group in enumerate(GROUPS):
            group_rows = [row for row in rows if row.household.group == group]
            group_income = sum(row.household.weight * row.income for row in group_rows)
            group_tax = sum(row.household.weight * row.tax for row in group_rows)
            self.assertAlmostEqual(
                snapshot.effective_tax_rate_by_group[index].value,
                group_tax / group_income,
            )
            expected_cost = sum(
                row.household.weight
                * (row.donation - tax_saving(row.income, row.donation, self.rates, self.thresholds))
                for row in group_rows
            )
            self.assertAlmostEqual(snapshot.donation_cost_by_group[index].value, expected_cost)
        # 高低收入组户均收入比
        high_mean = sum(r.household.weight * r.income for r in rows if r.household.group == "high") / sum(
            r.household.weight for r in rows if r.household.group == "high")
        low_mean = sum(r.household.weight * r.income for r in rows if r.household.group == "low") / sum(
            r.household.weight for r in rows if r.household.group == "low")
        self.assertAlmostEqual(snapshot.high_low_mean_income_ratio.value, high_mean / low_mean)

    def test_negative_wealth_and_nonpositive_denominators_are_unavailable(self):
        household = HouseholdAgent("h1", "mid", 2, 1, 10, 100, 50, 0)
        result = self.result_rows([self.row(household, wealth=-5.0, income=10.0)])
        snapshot = compute_inequality(result, rates=self.rates, thresholds=self.thresholds)
        self.assertFalse(snapshot.wealth_gini.available)
        self.assertIsNone(snapshot.wealth_gini.value)
        self.assertIn("负", snapshot.wealth_gini.reason)
        self.assertTrue(all(not m.available for m in snapshot.wealth_share_by_group))
        self.assertIn("负", snapshot.wealth_share_by_group[0].reason)
        zero_income = self.result_rows([self.row(household, wealth=10.0, income=0.0)])
        snapshot_zero = compute_inequality(zero_income, rates=self.rates, thresholds=self.thresholds)
        self.assertFalse(snapshot_zero.income_gini_pretax.available)
        self.assertFalse(snapshot_zero.income_gini_posttax.available)
        self.assertTrue(all(not m.available for m in snapshot_zero.income_share_by_group))
        self.assertTrue(all(not m.available for m in snapshot_zero.effective_tax_rate_by_group))

    def test_group_of_override_and_middle_share_unavailable(self):
        result, = simulate(self.households, self.accounts, self.scenario(1))
        group_of = {household.id: "high" for household in self.households}
        snapshot = compute_inequality(
            result, rates=self.rates, thresholds=self.thresholds, group_of=group_of)
        self.assertAlmostEqual(snapshot.middle_household_share.value, 0.0)
        self.assertAlmostEqual(snapshot.middle_population_share.value, 0.0)
        self.assertAlmostEqual(snapshot.income_share_by_group[4].value, 1.0)
        self.assertFalse(snapshot.high_low_mean_income_ratio.available)
        with self.assertRaises(ValueError):
            compute_inequality(result, group_of={self.households[0].id: "high"})
        with self.assertRaises(ValueError):
            compute_inequality(result, group_of={**group_of, self.households[0].id: "unknown"})

    def test_donation_cost_cross_bracket_manual(self):
        # 收入 45、捐赠 40、门槛 (10,20,30,40)：T(45)−T(5)=8，实际成本 40−8=32
        household = HouseholdAgent("h", "high", 1, 1, 45, 0, 0, 0)
        result = self.result_rows([
            self.row(household, income=45.0, donation=40.0, wealth=100.0)])
        snapshot = compute_inequality(
            result, rates=(.05, .10, .20, .30, .35), thresholds=(10, 20, 30, 40))
        self.assertAlmostEqual(
            tax_saving(45.0, 40.0, (.05, .10, .20, .30, .35), (10, 20, 30, 40)), 8.0)
        self.assertAlmostEqual(snapshot.donation_cost_by_group[4].value, 32.0)

    def test_missing_tax_basis_marks_donation_cost_unavailable(self):
        result, = simulate(self.households, self.accounts, self.scenario(1))
        snapshot = compute_inequality(result)
        self.assertTrue(all(not m.available for m in snapshot.donation_cost_by_group))
        self.assertIn("缺少", snapshot.donation_cost_by_group[0].reason)
        self.assertTrue(snapshot.income_gini_pretax.available)


class InteractionAnalysisTests(Phase3ExtBase):
    def setUp(self):
        super().setUp()
        self.base = replace(self.scenario(5), intensity=0)
        self.accounts = Accounts(10000, 2000, 500)
        self.secondary = {"rates": (.10, .15, .25, .35, .40)}
        self.third = {"intensity": 1.0}

    def term(self, report, year, key):
        for item in report.years:
            if item.year == year:
                return next(t for t in item.terms if t.key == key)
        raise AssertionError("year not found: " + str(year))

    def test_identical_scenarios_have_zero_interaction(self):
        report = analyze_interaction(
            self.households, self.accounts, self.base, intervention_year=1)
        self.assertEqual(report.scenarios, ("S0", "S2", "S3", "S23"))
        self.assertEqual([item.year for item in report.years], [1, 2, 3, 4, 5])
        for item in report.years:
            for t in item.terms:
                if t.interaction.available:
                    self.assertAlmostEqual(t.interaction.value, 0.0, places=9)
                    self.assertAlmostEqual(t.e_secondary.value, 0.0, places=9)
                    self.assertAlmostEqual(t.e_third.value, 0.0, places=9)
                    self.assertAlmostEqual(t.e_joint.value, 0.0, places=9)
        # 指标不可用（如缺失低收入组时高/低均值比）传播为不可用，而不是补 0
        group_of = {
            household.id: ("high" if household.group == "high" else "mid")
            for household in self.households
        }
        report_no_low = analyze_interaction(
            self.households, self.accounts, self.base, intervention_year=1,
            group_of=group_of)
        unavailable = self.term(report_no_low, 1, "total:high_low_mean_income_ratio")
        self.assertFalse(unavailable.interaction.available)
        self.assertIsNone(unavailable.interaction.value)
        self.assertIn("不可用", unavailable.interaction.reason)

    def test_single_policy_change_has_zero_interaction(self):
        report_secondary = analyze_interaction(
            self.households, self.accounts, self.base, intervention_year=1,
            secondary_changes={"medical_standard": 2000})
        for item in report_secondary.years:
            for t in item.terms:
                if t.interaction.available:
                    self.assertAlmostEqual(t.interaction.value, 0.0, places=9)
                if t.e_third.available:
                    self.assertAlmostEqual(t.e_third.value, 0.0, places=9)
                if t.e_joint.available:
                    self.assertAlmostEqual(t.e_joint.value, t.e_secondary.value, places=9)
        report_third = analyze_interaction(
            self.households, self.accounts, self.base, intervention_year=1,
            third_changes=self.third)
        for item in report_third.years:
            for t in item.terms:
                if t.interaction.available:
                    self.assertAlmostEqual(t.interaction.value, 0.0, places=9)
                if t.e_secondary.available:
                    self.assertAlmostEqual(t.e_secondary.value, 0.0, places=9)
                if t.e_joint.available:
                    self.assertAlmostEqual(t.e_joint.value, t.e_third.value, places=9)

    def test_manual_nonzero_interaction_matches_formula(self):
        report = analyze_interaction(
            self.households, self.accounts, self.base, intervention_year=0,
            secondary_changes=self.secondary, third_changes=self.third)
        year1 = report.years[0]
        self.assertEqual(year1.year, 1)
        tax_term = next(t for t in year1.terms if t.key == "total:government_tax")
        base_rows = simulate(self.households, self.accounts, self.base)[0].households
        high = next(row for row in base_rows if row.household.group == "high")
        baseline_rates = self.base.rates
        policy_rates = self.secondary["rates"]
        donation = min(self.third["intensity"] * self.donate(high.household, 0),
                       high.household.savings + high.income - high.tax)
        saving_base = tax_saving(high.income, donation, baseline_rates, self.thresholds)
        saving_policy = tax_saving(high.income, donation, policy_rates, self.thresholds)
        expected = -(saving_policy - saving_base) * high.household.weight
        self.assertGreater(abs(expected), 1e-6)
        self.assertAlmostEqual(tax_term.interaction.value, expected, places=9)
        self.assertEqual(tax_term.interaction.unit, "CNY/year")
        share_term = next(t for t in year1.terms if t.key == "high:net_wealth_share")
        self.assertEqual(share_term.value_unit, "ratio")
        self.assertEqual(share_term.difference_unit, "percentage_point")
        self.assertEqual(share_term.interaction.unit, "percentage_point")
        self.assertAlmostEqual(
            share_term.interaction.value,
            share_term.e_joint.value - share_term.e_secondary.value - share_term.e_third.value,
            places=9,
        )

    def test_pre_intervention_years_are_identical(self):
        report = analyze_interaction(
            self.households, self.accounts, self.base, intervention_year=2,
            secondary_changes=self.secondary, third_changes=self.third)
        for item in report.years[:2]:
            for t in item.terms:
                if t.interaction.available:
                    self.assertAlmostEqual(t.interaction.value, 0.0, places=9)
                    self.assertAlmostEqual(t.e_secondary.value, 0.0, places=9)
                    self.assertAlmostEqual(t.e_third.value, 0.0, places=9)
        affected = [
            t for t in report.years[2].terms
            if t.interaction.available and abs(t.interaction.value) > 1e-9
        ]
        self.assertTrue(affected)

    def test_disallowed_or_invalid_parameters_are_rejected(self):
        for changes in (
            {"spending_fraction": .5},
            {"wealth_basis": "assets"},
            {"tax_schedule": "no_redistribution"},
            {"debt_half_width": 0.01},
            {"unknown": 1},
        ):
            with self.subTest(changes=changes):
                with self.assertRaises(ValueError):
                    analyze_interaction(
                        self.households, self.accounts, self.base, intervention_year=1,
                        secondary_changes=changes)
        for changes in (
            {"rates": self.secondary["rates"]},
            {"thresholds": self.thresholds},
            {"medical_standard": 2000},
            {"unknown": 1},
        ):
            with self.subTest(changes=changes):
                with self.assertRaises(ValueError):
                    analyze_interaction(
                        self.households, self.accounts, self.base, intervention_year=1,
                        third_changes=changes)
        with self.assertRaises(ValueError):
            analyze_interaction(
                self.households, self.accounts, self.base, intervention_year=1,
                secondary_changes={"rates": self.secondary["rates"]},
                third_changes={"rates": self.secondary["rates"]})
        with self.assertRaises(ValueError):
            analyze_interaction(
                self.households, self.accounts, self.base, intervention_year=1,
                secondary_changes={"rates": (.05, .10, .20, .30, .50)})
        with self.assertRaises(ValueError):
            analyze_interaction(
                self.households, self.accounts, self.base, intervention_year=1,
                secondary_changes={"medical_standard": -1})
        with self.assertRaises(ValueError):
            analyze_interaction(
                self.households, self.accounts, self.base, intervention_year=9,
                secondary_changes=self.secondary)

    def test_different_samples_or_horizons_are_rejected(self):
        scenarios = build_interaction_scenarios(
            self.base, secondary_changes=self.secondary, third_changes=self.third)
        paths = interaction_paths(
            self.households, self.accounts, self.base, intervention_year=1,
            secondary_changes=self.secondary, third_changes=self.third)
        report = interaction_from_paths(
            paths, baseline=scenarios["S0"], policies=scenarios, intervention_year=1)
        self.assertEqual(len(report.years), 5)
        other_sample = (replace(self.households[0], weight=5.0),) + self.households[1:]
        bad_paths = dict(paths)
        bad_paths["S3"] = policy_path(
            other_sample, self.accounts, scenarios["S0"], scenarios["S3"],
            intervention_year=1)
        with self.assertRaisesRegex(ValueError, "相同初始家庭样本"):
            interaction_from_paths(
                bad_paths, baseline=scenarios["S0"], policies=scenarios,
                intervention_year=1)
        short_paths = dict(paths)
        short_paths["S23"] = paths["S23"][:-1]
        with self.assertRaisesRegex(ValueError, "相同期限"):
            interaction_from_paths(
                short_paths, baseline=scenarios["S0"], policies=scenarios,
                intervention_year=1)
        early = interaction_paths(
            self.households, self.accounts, self.base, intervention_year=0,
            secondary_changes=self.secondary, third_changes=self.third)
        with self.assertRaisesRegex(ValueError, "生效前"):
            interaction_from_paths(
                early, baseline=scenarios["S0"], policies=scenarios,
                intervention_year=2)

    def test_interaction_equals_joint_minus_individual_effects(self):
        report = analyze_interaction(
            self.households, self.accounts, self.base, intervention_year=1,
            secondary_changes=self.secondary, third_changes=self.third)
        for item in report.years:
            for t in item.terms:
                if not t.interaction.available:
                    continue
                self.assertAlmostEqual(
                    t.interaction.value,
                    t.e_joint.value - t.e_secondary.value - t.e_third.value,
                    places=9,
                )


class BatchExperimentTests(Phase3ExtBase):
    def setUp(self):
        super().setUp()
        self.base = replace(self.scenario(10), intensity=0)
        self.accounts = Accounts(10000, 2000, 500)
        self.policy_rates = (.10, .15, .25, .35, .40)
        self.equal_consumption = ConsumptionPolicy(
            "group_fraction", fractions={group: .3 for group in GROUPS})
        self.specs = (
            ExperimentSpec("e_rates", "提高税率", {"rates": self.policy_rates}),
            ExperimentSpec(
                "e_medical", "提高社保标准并延后实施",
                {"medical_standard": 2000, "intervention_year": 2}),
            ExperimentSpec(
                "e_consumption", "统一改为 30% 消费",
                {"spending_fraction": self.equal_consumption}),
        )
        self.default_year = 1

    def run_batch(self, specs, *, include_annual=True, years=None):
        base = self.base if years is None else replace(self.base, years=years)
        default_year = self.default_year if years is None else 0
        return run_experiments(
            self.households, self.accounts, base, specs,
            intervention_year=default_year, include_annual=include_annual)

    def test_batch_matches_individual_runs_and_is_reproducible(self):
        first = self.run_batch(self.specs)
        second = self.run_batch(self.specs)
        self.assertEqual(first, second)
        for spec, result in zip(self.specs, first):
            self.assertEqual(
                result,
                self.run_batch([spec])[0],
            )
        result = first[0]
        self.assertEqual(result.terminal_year, 10)
        self.assertEqual(len(result.annual), 10)
        self.assertEqual([item["year"] for item in result.annual], list(range(1, 11)))
        path = policy_path(
            self.households, self.accounts, self.base,
            replace(self.base, rates=self.policy_rates), intervention_year=1)
        expected_wealth = sum(
            row.household.weight * row.wealth for row in path[-1].households)
        self.assertAlmostEqual(result.terminal["total:net_wealth"].value, expected_wealth)
        expected_donation = sum(
            sum(row.household.weight * row.donation for row in snapshot.households)
            for snapshot in path
        )
        self.assertAlmostEqual(
            result.terminal["cumulative_donation"].value, expected_donation)
        self.assertEqual(result.terminal["cumulative_donation"].unit, "CNY")

    def test_changed_and_ineffective_parameters_are_recorded(self):
        noop = ExperimentSpec(
            "e_noop", "与基准完全相同",
            {"rates": self.base.rates, "medical_standard": 1500, "intervention_year": 1})
        empty = ExperimentSpec("e_empty", "无变更", {})
        results = self.run_batch(self.specs + (noop, empty))
        rates, medical, consumption, noop_result, empty_result = results
        self.assertEqual(rates.changed_parameters, ("rates",))
        self.assertEqual(rates.requested_parameters, ("rates",))
        self.assertEqual(rates.ineffective_parameters, ())
        self.assertEqual(
            medical.changed_parameters, ("intervention_year", "medical_standard"))
        self.assertEqual(medical.intervention_year, 2)
        self.assertEqual(consumption.changed_parameters, ("spending_fraction",))
        self.assertEqual(noop_result.changed_parameters, ())
        self.assertEqual(
            noop_result.ineffective_parameters,
            ("intervention_year", "medical_standard", "rates"))
        self.assertEqual(empty_result.changed_parameters, ())
        self.assertEqual(empty_result.requested_parameters, ())
        # 空变更实验等价于基准路径
        baseline_path = simulate(self.households, self.accounts, self.base)
        expected = sum(row.household.weight * row.wealth for row in baseline_path[-1].households)
        self.assertAlmostEqual(empty_result.terminal["total:net_wealth"].value, expected)

    def test_illegal_specs_are_rejected_atomically(self):
        valid = ExperimentSpec("e_ok", "正常", {"medical_standard": 2000})
        cases = [
            ExperimentSpec("e_ok", "重复 ID", {"medical_standard": 1600}),
            ExperimentSpec("e_unknown", "未知参数", {"spending_target": .5}),
            ExperimentSpec("e_bad_rate", "超出带宽", {"rates": (.05, .10, .20, .30, .50)}),
            ExperimentSpec("e_bad_year", "越界年份", {"intervention_year": 11}),
            ExperimentSpec("e_neg_year", "负年份", {"intervention_year": -1}),
            ExperimentSpec("e_bad_med", "负标准", {"medical_standard": -1}),
            ExperimentSpec("e_bad_cb", "非函数捐赠", {"donation_amount": 10}),
            "not a spec",
        ]
        with self.assertRaises(ValueError):
            ExperimentSpec("", "空 ID", {})
        with self.assertRaises(ValueError):
            ExperimentSpec("e_desc", None, {})
        with self.assertRaises(ValueError):
            ExperimentSpec("e_dup_key", "重复参数", (("rates", self.policy_rates), ("rates", self.policy_rates)))
        for bad in cases:
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    self.run_batch((valid, bad))
        with self.assertRaises(ValueError):
            run_experiments(
                self.households, self.accounts, self.base, (valid,),
                intervention_year=1, group_of={self.households[0].id: "low"})
        with self.assertRaises(ValueError):
            run_experiments(
                self.households, self.accounts, self.base, (valid,),
                intervention_year=1, group_of={
                    household.id: "unknown" for household in self.households})
        with self.assertRaises(ValueError):
            run_experiments(
                self.households, self.accounts, self.base, (valid,),
                intervention_year=12)
        with self.assertRaises(ValueError):
            run_experiments(
                self.households, None, self.base, (valid,), intervention_year=1)

    def test_annual_metrics_are_optional(self):
        without = self.run_batch(self.specs[:1], include_annual=False)
        self.assertIsNone(without[0].annual)
        self.assertEqual(self.run_batch(()), ())
        self.assertIn("total:net_wealth", without[0].terminal)
        self.assertIn("cumulative_donation", without[0].terminal)
        self.assertNotIn("year", without[0].terminal)

    def test_zero_year_horizon(self):
        result, = self.run_batch(
            (ExperimentSpec("e_zero", "零年", {"medical_standard": 2000}),),
            years=0, include_annual=True)
        self.assertIsNone(result.terminal_year)
        self.assertEqual(result.terminal, {})
        self.assertEqual(result.annual, ())
        self.assertEqual(result.changed_parameters, ("medical_standard",))

    def test_consumption_policy_change_takes_effect(self):
        baseline_result, changed_result = self.run_batch((
            ExperimentSpec("e_base", "基准", {}),
            ExperimentSpec("e_high_consumption", "提高消费", {
                "spending_fraction": ConsumptionPolicy(
                    "group_fraction",
                    fractions={"low": .9, "lower_mid": .6, "mid": .4, "upper_mid": .2, "high": .1}),
            }),
        ))
        self.assertNotAlmostEqual(
            baseline_result.terminal["total:net_wealth"].value,
            changed_result.terminal["total:net_wealth"].value)
        self.assertAlmostEqual(
            baseline_result.annual[0]["total:net_wealth"].value,
            changed_result.annual[0]["total:net_wealth"].value,
            places=6)
        self.assertTrue(any(
            abs(baseline_result.annual[index]["total:net_wealth"].value
                - changed_result.annual[index]["total:net_wealth"].value) > 1e-6
            for index in range(1, 10)
        ))


class ExperimentStoreTests(Phase3ExtBase):
    def setUp(self):
        super().setUp()
        from backend.experiment_store import (
            DonationPolicy,
            capture_experiment,
        )

        self.donation_policy = DonationPolicy("constant_amount", {"amount": 20})
        self.base = replace(
            self.scenario(5), intensity=.5, donation_amount=self.donation_policy,
            tax_threshold_schedule={year: self.thresholds for year in range(1, 6)},
        )
        self.accounts = Accounts(10000, 2000, 500)
        self.grouping = GroupingConfig(
            "fixed_threshold", "annual_income", "each_snapshot",
            threshold_schedule={year: (5, 10, 20, 40) for year in range(0, 6)},
            tie_method="lower",
        )
        self.record = capture_experiment(
            experiment_id="exp-001",
            name="测试实验",
            baseline=self.base,
            households=self.households,
            accounts=self.accounts,
            intervention_year=2,
            grouping=self.grouping,
            model_version="test-model",
            seed=20261216,
            initial_sample_id="fixture-5",
            output_summary={"terminal": {"netWealth": 123.4}},
        )

    def test_save_load_roundtrip_and_schema(self):
        from backend.experiment_store import load_experiment, save_experiment

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "experiment.json"
            saved = save_experiment(self.record, path)
            text = saved.read_text(encoding="utf-8")
            loaded = load_experiment(saved)
            self.assertEqual(loaded, self.record)
        data = json.loads(text)
        for key in (
            "schemaVersion", "experimentId", "name", "contractVersion", "modelVersion",
            "statisticsDefinition", "years", "interventionYear", "rates", "rules",
            "donationPolicy", "taxThresholdSchedule", "grouping", "initialSample",
            "seed", "initialAccounts", "outputSummary",
        ):
            self.assertIn(key, data)
        self.assertEqual(data["schemaVersion"], "1.0")
        self.assertEqual(data["experimentId"], "exp-001")
        self.assertEqual(data["initialSample"]["householdCount"], len(self.households))
        self.assertEqual(len(data["initialSample"]["checksum"]), 64)
        self.assertEqual(data["seed"], 20261216)
        self.assertNotIn("labor0", text)
        self.assertNotIn("\"h1\"", text)
        self.assertNotIn("NaN", text)
        self.assertNotIn("Infinity", text)

    def test_rerun_matches_original_results(self):
        from backend.experiment_store import load_experiment, save_experiment

        with tempfile.TemporaryDirectory() as directory:
            path = save_experiment(self.record, Path(directory) / "e.json")
            loaded = load_experiment(path)
        original = simulate(self.households, self.accounts, self.base)
        self.assertEqual(loaded.rerun(self.households, self.accounts), original)
        built = loaded.build_scenario()
        self.assertEqual(simulate(self.households, self.accounts, built), original)
        self.assertEqual(built.rates, self.base.rates)
        self.assertEqual(built.intensity, self.base.intensity)
        self.assertEqual(loaded.build_grouping(), self.grouping)
        self.assertEqual(loaded.initial_sample_checksum,
                         __import__("backend.experiment_store", fromlist=["sample_checksum"]).sample_checksum(
                             self.households, self.accounts))

    def test_unreproducible_callback_is_rejected(self):
        from backend.experiment_store import (
            UnreproducibleExperimentError,
            capture_experiment,
        )

        lambda_base = replace(self.base, donation_amount=lambda household, year: 20.0)
        with self.assertRaises(UnreproducibleExperimentError):
            capture_experiment(
                experiment_id="exp-callback", name="回调", baseline=lambda_base,
                households=self.households, accounts=self.accounts,
                intervention_year=2)

    def test_invalid_saved_records_are_rejected(self):
        from backend.experiment_store import (
            experiment_record_from_dict,
            load_experiment,
            save_experiment,
        )

        original = self.record.to_dict()
        cases = []
        wrong_field = json.loads(json.dumps(original))
        wrong_field["unexpected"] = 1
        cases.append(("unknown field", wrong_field))
        missing = json.loads(json.dumps(original))
        missing.pop("rates")
        cases.append(("missing field", missing))
        wrong_schema = json.loads(json.dumps(original))
        wrong_schema["schemaVersion"] = "9.9"
        cases.append(("schema", wrong_schema))
        wrong_policy = json.loads(json.dumps(original))
        wrong_policy["donationPolicy"] = {"policyId": "eval_code", "params": {}}
        cases.append(("policy", wrong_policy))
        wrong_rules = json.loads(json.dumps(original))
        wrong_rules["rules"]["unexpected"] = 1
        cases.append(("rules", wrong_rules))
        wrong_rates = json.loads(json.dumps(original))
        wrong_rates["rates"] = [0.05, 0.10, 0.20]
        cases.append(("rates", wrong_rates))
        nan_summary = json.loads(json.dumps(original))
        nan_summary["outputSummary"] = {"x": float("nan")}
        cases.append(("nan", nan_summary))
        bad_consumption = json.loads(json.dumps(original))
        bad_consumption["rules"]["consumption"] = {"mode": "progressive"}
        cases.append(("consumption", bad_consumption))
        bad_grouping = json.loads(json.dumps(original))
        bad_grouping["grouping"]["mode"] = "unknown"
        cases.append(("grouping", bad_grouping))
        for label, data in cases:
            with self.subTest(label=label):
                with self.assertRaises(ValueError):
                    experiment_record_from_dict(data)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "broken.json"
            path.write_text("{not json", encoding="utf-8")
            with self.assertRaises(ValueError):
                load_experiment(path)
        tampered = json.loads(json.dumps(original))
        tampered["initialSample"]["checksum"] = "0" * 64
        record = experiment_record_from_dict(tampered)
        with self.assertRaisesRegex(ValueError, "校验摘要"):
            record.verify_sample(self.households, self.accounts)
        with self.assertRaises(ValueError):
            self.record.verify_sample(self.households, Accounts(0, 2000, 500))
        with self.assertRaisesRegex(ValueError, "户数"):
            self.record.verify_sample(self.households[:1], self.accounts)
        with tempfile.TemporaryDirectory() as directory:
            saved = save_experiment(self.record, Path(directory) / "ok.json")
            self.assertTrue(saved.exists())


class TimingAnalysisTests(Phase3ExtBase):
    def setUp(self):
        super().setUp()
        self.base = replace(self.scenario(10), intensity=0)
        self.policy = replace(
            self.base, rates=(.10, .15, .25, .35, .40), intensity=.5,
            donation_amount=self.donate)
        self.accounts = Accounts(10000, 2000, 500)

    def test_terminal_and_equal_duration_match_policy_paths(self):
        comparison = compare_timing(
            self.households, self.accounts, self.base, self.policy,
            [0, 3], horizons=(2, 5, 20))
        self.assertEqual(comparison.years, 10)
        self.assertEqual(comparison.horizons, (2, 5, 20))
        self.assertTrue(comparison.notes)
        self.assertIn("不", comparison.notes)
        case0, case3 = comparison.cases
        self.assertEqual(case0.intervention_year, 0)
        self.assertEqual(case0.first_affected_year, 1)
        self.assertEqual(case0.policy_active_years_at_terminal, 10)
        self.assertEqual(case0.terminal_year, 10)
        path0 = policy_path(
            self.households, self.accounts, self.base, self.policy, intervention_year=0)
        expected_wealth = sum(
            row.household.weight * row.wealth for row in path0[-1].households)
        self.assertAlmostEqual(case0.terminal["net_wealth"].value, expected_wealth)
        self.assertEqual(case0.terminal["net_wealth"].unit, "CNY")
        self.assertEqual(case0.terminal["low:net_wealth_share"].unit, "ratio")
        self.assertEqual(case0.terminal["middle_population_share"].unit, "ratio")
        expected_tax = sum(
            sum(row.household.weight * row.tax for row in snapshot.households)
            for snapshot in path0)
        self.assertAlmostEqual(
            case0.terminal["cumulative_income_tax"].value, expected_tax)
        self.assertEqual(case0.terminal["cumulative_income_tax"].unit, "CNY")
        expected_donation = sum(
            sum(row.household.weight * row.donation for row in snapshot.households)
            for snapshot in path0)
        self.assertAlmostEqual(
            case0.terminal["cumulative_donation"].value, expected_donation)
        durations0 = dict(case0.equal_duration)
        self.assertIn(2, durations0)
        self.assertIn(5, durations0)
        self.assertEqual(case0.unavailable_horizons, (20,))
        self.assertAlmostEqual(
            durations0[2]["net_wealth"].value,
            sum(row.household.weight * row.wealth for row in path0[1].households))
        self.assertEqual(case3.intervention_year, 3)
        self.assertEqual(case3.first_affected_year, 4)
        self.assertEqual(case3.policy_active_years_at_terminal, 7)
        path3 = policy_path(
            self.households, self.accounts, self.base, self.policy, intervention_year=3)
        durations3 = dict(case3.equal_duration)
        self.assertIn(2, durations3)
        self.assertAlmostEqual(
            durations3[2]["net_wealth"].value,
            sum(row.household.weight * row.wealth for row in path3[4].households))
        self.assertNotAlmostEqual(
            durations0[2]["net_wealth"].value, durations3[2]["net_wealth"].value)
        self.assertAlmostEqual(
            case3.terminal["middle_population_share"].value,
            sum(row.household.weight * row.household.people
                for row in path3[-1].households if row.household.group == "mid")
            / sum(row.household.weight * row.household.people
                  for row in path3[-1].households))

    def test_invalid_inputs_are_rejected(self):
        for years in ([1, 1], [-1], [11], ["1"]):
            with self.subTest(years=years):
                with self.assertRaises(ValueError):
                    compare_timing(
                        self.households, self.accounts, self.base, self.policy, years)
        for horizons in ((0,), (-1,), ("5",), (2, 2)):
            with self.subTest(horizons=horizons):
                with self.assertRaises(ValueError):
                    compare_timing(
                        self.households, self.accounts, self.base, self.policy,
                        [1], horizons=horizons)
        with self.assertRaises(ValueError):
            compare_timing(
                self.households, self.accounts, self.base,
                replace(self.policy, years=5), [1])
        with self.assertRaises(ValueError):
            compare_timing(self.households, None, self.base, self.policy, [1])
        with self.assertRaises(ValueError):
            compare_timing((), self.accounts, self.base, self.policy, [1])
        with self.assertRaises(ValueError):
            compare_timing(
                self.households, self.accounts, self.base, self.policy, [1],
                group_of={self.households[0].id: "low"})

    def test_zero_year_horizon(self):
        base0 = replace(self.base, years=0)
        policy0 = replace(self.policy, years=0)
        comparison = compare_timing(
            self.households, self.accounts, base0, policy0, [0], horizons=(1,))
        case, = comparison.cases
        self.assertIsNone(case.terminal_year)
        self.assertEqual(case.terminal, {})
        self.assertEqual(case.equal_duration, ())
        self.assertEqual(case.unavailable_horizons, (1,))
        self.assertEqual(case.policy_active_years_at_terminal, 0)


class ExportTests(Phase3ExtBase):
    def setUp(self):
        super().setUp()
        self.donation = DonationPolicy("constant_amount", {"amount": 20})
        self.base = replace(
            self.scenario(5), intensity=0, donation_amount=self.donation)
        self.policy = replace(
            self.base, rates=(.10, .15, .25, .35, .40), intensity=.5,
            donation_amount=self.donation)
        self.accounts = Accounts(10000, 2000, 500)
        self.record = capture_experiment(
            experiment_id="exp-export",
            name="导出测试",
            baseline=self.base,
            households=self.households,
            accounts=self.accounts,
            intervention_year=1,
            grouping=GroupingConfig("fixed_initial", "annual_income", "each_snapshot"),
            model_version="test-model",
            initial_sample_id="fixture-5",
        )
        self.specs = (
            ExperimentSpec("e_rates", "提高税率", {"rates": self.policy.rates}),
            ExperimentSpec("e_medical", "提高社保标准", {"medical_standard": 2000}),
        )

    def read_csv(self, path):
        with open(path, "r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            return list(reader.fieldnames), list(reader)

    def export(self, directory, *, specs=None, secondary=None, third=None, group_of=None):
        return export_experiment_bundle(
            directory,
            record=self.record,
            households=self.households,
            accounts=self.accounts,
            policy=self.policy,
            intervention_year=1,
            specs=self.specs if specs is None else specs,
            secondary_changes=secondary,
            third_changes=third,
            group_of=group_of,
        )

    def test_bundle_exports_six_files_with_expected_schema(self):
        with tempfile.TemporaryDirectory() as directory:
            paths = self.export(
                directory,
                secondary={"rates": self.policy.rates},
                third={"intensity": 1.0})
            self.assertEqual(set(paths), {
                "annual_statistics.csv", "group_statistics.csv",
                "policy_effects.csv", "interaction_effects.csv",
                "experiment_config.json", "aggregate_results.json",
            })
            for name, path in paths.items():
                self.assertTrue(Path(path).exists(), name)
                if name.endswith(".csv"):
                    self.assertTrue(Path(path).read_bytes().startswith(b"\xef\xbb\xbf"), name)
                text = Path(path).read_text(encoding="utf-8-sig")
                for household in self.households:
                    self.assertNotIn(household.id, text)
            annual_fields, annual_rows = self.read_csv(paths["annual_statistics.csv"])
            self.assertEqual(annual_fields, list(ANNUAL_FIELDS))
            self.assertEqual(len(annual_rows), len(self.specs) * 5 * 26)
            self.assertEqual(
                {row["experimentId"] for row in annual_rows}, {"e_rates", "e_medical"})
            rates_rows = [row for row in annual_rows if row["experimentId"] == "e_rates"]
            self.assertEqual({row["year"] for row in rates_rows}, {"1", "2", "3", "4", "5"})
            net_wealth_row = next(
                row for row in rates_rows
                if row["year"] == "5" and row["metric"] == "total:net_wealth")
            in_memory = run_experiments(
                self.households, self.accounts, self.base, self.specs,
                intervention_year=1, include_annual=True)
            expected = in_memory[0].annual[-1]["total:net_wealth"].value
            self.assertAlmostEqual(float(net_wealth_row["value"]), expected, places=6)
            self.assertEqual(net_wealth_row["unit"], "CNY")
            self.assertEqual(net_wealth_row["available"], "true")
            self.assertEqual(net_wealth_row["reason"], "")

            group_fields, group_rows = self.read_csv(paths["group_statistics.csv"])
            self.assertEqual(group_fields, list(GROUP_FIELDS))
            self.assertEqual(len(group_rows), len(self.specs) * 5 * 5 * 3)
            self.assertEqual({row["group"] for row in group_rows}, set(GROUPS))

            effect_fields, effect_rows = self.read_csv(paths["policy_effects.csv"])
            self.assertEqual(effect_fields, list(EFFECT_FIELDS))
            self.assertEqual(len(effect_rows), 5 * 26)
            share_row = next(
                row for row in effect_rows
                if row["year"] == "2" and row["metric"] == "low:net_wealth_share")
            self.assertEqual(share_row["effectUnit"], "percentage_point")
            self.assertEqual(share_row["unit"], "ratio")
            self.assertAlmostEqual(
                float(share_row["effect"]),
                (float(share_row["intervention"]) - float(share_row["baseline"])) * 100,
                places=6)
            tax_row = next(
                row for row in effect_rows
                if row["year"] == "2" and row["metric"] == "total:government_tax")
            self.assertEqual(tax_row["effectUnit"], "CNY/year")

            interaction_fields, interaction_rows = self.read_csv(
                paths["interaction_effects.csv"])
            self.assertEqual(interaction_fields, list(INTERACTION_FIELDS))
            self.assertEqual(len(interaction_rows), 5 * 26)
            for row in interaction_rows:
                if row["interactionAvailable"] != "true":
                    continue
                self.assertAlmostEqual(
                    float(row["interaction"]),
                    float(row["eJoint"]) - float(row["eSecondary"]) - float(row["eThird"]),
                    places=6)

            aggregate = json.loads(
                Path(paths["aggregate_results.json"]).read_text(encoding="utf-8"))
            self.assertEqual(aggregate["schemaVersion"], "1.0")
            self.assertEqual(aggregate["initialSample"]["checksum"],
                             self.record.initial_sample_checksum)
            self.assertEqual(aggregate["experiments"][0]["id"], "e_rates")
            self.assertAlmostEqual(
                aggregate["experiments"][0]["terminal"]["total:net_wealth"]["value"],
                expected, places=6)
            self.assertEqual(len(aggregate["interaction"]["years"]), 5)
            config = json.loads(
                Path(paths["experiment_config.json"]).read_text(encoding="utf-8"))
            self.assertEqual(config, self.record.to_dict())
            for path in paths.values():
                if str(path).endswith(".json"):
                    text = Path(path).read_text(encoding="utf-8")
                    self.assertNotIn("NaN", text)
                    self.assertNotIn("Infinity", text)

    def test_zero_available_and_unavailable_are_distinguished(self):
        group_of = {household.id: "mid" for household in self.households}
        with tempfile.TemporaryDirectory() as directory:
            paths = self.export(
                directory, secondary={"rates": self.policy.rates},
                third={"intensity": 1.0}, group_of=group_of)
            _fields, rows = self.read_csv(paths["annual_statistics.csv"])
            rate_rows = [row for row in rows if row["experimentId"] == "e_rates" and row["year"] == "5"]
            zero_row = next(row for row in rate_rows if row["metric"] == "low:net_wealth")
            self.assertEqual(zero_row["value"], "0")
            self.assertEqual(zero_row["available"], "true")
            self.assertEqual(zero_row["reason"], "")
            unavailable = next(
                row for row in rate_rows
                if row["metric"] == "total:high_low_mean_income_ratio")
            self.assertEqual(unavailable["value"], "")
            self.assertEqual(unavailable["available"], "false")
            self.assertTrue(unavailable["reason"])

    def test_experiment_config_json_accepts_dict_and_rejects_bad_payload(self):
        with tempfile.TemporaryDirectory() as directory:
            path = write_experiment_config_json(
                Path(directory) / "config.json", self.record.to_dict())
            self.assertEqual(
                json.loads(path.read_text(encoding="utf-8")), self.record.to_dict())
            with self.assertRaises(ValueError):
                write_experiment_config_json(Path(directory) / "bad.json", "not-a-dict")
            with self.assertRaises(ValueError):
                write_experiment_config_json(
                    Path(directory) / "nan.json", {"value": float("nan")})
