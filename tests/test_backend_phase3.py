"""第三阶段 P0 回归：分组口径、年份语义与序列化契约字段。

覆盖任务 1/2/3 的后端侧（Metric 结构、财富口径、人口字段）与任务 4/5。
"""

import json
import unittest
from dataclasses import replace

from backend.grouping import INCOME_MEASURES, GroupingConfig, assign_groups
from backend.serialization import build_comparison_payload, serialize_comparison
from backend.simulation import (
    Accounts,
    HouseholdAgent,
    Rules,
    Scenario,
    compare,
    first_affected_snapshot,
    simulate,
)
from reference.model import GROUPS


class Phase3P0Tests(unittest.TestCase):
    thresholds = (30, 60, 100, 200)
    rates = (.05, .10, .20, .30, .35)

    def setUp(self):
        self.households = (
            HouseholdAgent("h1", "low", 1, 2, 10, 100, 50, 0),
            HouseholdAgent("h2", "lower_mid", 2, 1.5, 25, 300, 100, 0.01),
            HouseholdAgent("h3", "mid", 3, 1, 50, 500, 300, 0),
            HouseholdAgent("h4", "upper_mid", 2, .5, 90, 800, 400, 0),
            HouseholdAgent("h5", "high", 4, 1, 150, 2000, 1000, 0),
        )
        self.rules = Rules(
            thresholds=self.thresholds,
            wealth_basis="net",
            debt_half_width=0.02,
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
        self.baseline = Scenario(3, self.rules, self.rates, 0, lambda _household, _year: 10)
        self.accounts = Accounts(10000, 2000, 500)
        self.fixed_initial = GroupingConfig("fixed_initial", "annual_income", "each_snapshot")

    def threshold_config(self, measure="annual_income"):
        return GroupingConfig(
            "fixed_threshold", measure, "each_snapshot",
            thresholds=(10, 30, 60, 100), tie_method="lower",
        )

    # ---------------------------------------------------------------- 任务 4
    def test_annual_income_measure_really_participates(self):
        incomes = {household.id: household.labor0 for household in self.households}
        assignments, _, actual, _ = assign_groups(
            self.households, incomes, self.threshold_config()
        )
        self.assertEqual(
            [assignments[household.id] for household in self.households],
            ["low", "lower_mid", "mid", "upper_mid", "high"],
        )
        self.assertAlmostEqual(sum(actual), 1.0)
        self.assertEqual(INCOME_MEASURES, ("annual_income",))

    def test_unsupported_income_measure_is_rejected(self):
        for measure in ("", "   ", "nonsense", "disposable_income", "annual-income", "ANNUAL_INCOME"):
            with self.subTest(measure=measure):
                with self.assertRaises(ValueError) as caught:
                    self.threshold_config(measure).check()
                self.assertIn("income_measure", str(caught.exception))
                if measure.strip():
                    self.assertIn("annual_income", str(caught.exception))

    def test_income_measure_type_and_missing_are_rejected(self):
        for measure in (None, 3, b"annual_income", []):
            with self.subTest(measure=measure):
                config = replace(self.threshold_config(), income_measure=measure)
                with self.assertRaises(ValueError):
                    config.check()

    def test_dynamic_grouping_still_needs_incomes(self):
        with self.assertRaises(ValueError):
            assign_groups(self.households, None, self.threshold_config())

    # ---------------------------------------------------------------- 任务 5
    def test_year_index_uses_zero_growth_in_first_snapshot(self):
        path = simulate(self.households, self.accounts, replace(self.baseline, years=2))
        low = path[0].households[0]
        expected_first = 10 + 0.02 * (100 + 50 - 0)
        self.assertAlmostEqual(low.income, expected_first)
        second = path[1].households[0]
        basis = low.household.savings + low.household.fixed_assets - 0
        self.assertAlmostEqual(second.income, 10 * 1.05 + 0.02 * basis)
        self.assertEqual([result.year for result in path], [1, 2])

    def test_first_affected_snapshot_helper(self):
        for value, expected in ((0, 1), (1, 2), (15, 16), (49, 50), (50, 51)):
            with self.subTest(value=value):
                self.assertEqual(first_affected_snapshot(value), expected)
        for bad in (-1, 1.5, "15", None, True):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    first_affected_snapshot(bad)

    def test_policy_first_effect_boundary(self):
        baseline = replace(self.baseline, years=50)
        policy = replace(baseline, rates=(.10, .15, .25, .35, .40))
        for start, expected in ((0, 1), (1, 2), (15, 16), (49, 50)):
            with self.subTest(start=start):
                base, changed = compare(
                    self.households, self.accounts, baseline, policy,
                    intervention_year=start,
                )
                self.assertEqual(base[:start], changed[:start])
                first = next(
                    index for index, (left, right) in enumerate(zip(base, changed))
                    if left != right
                )
                self.assertEqual(changed[first].year, expected)
                self.assertEqual(changed[first].year, first_affected_snapshot(start))
        base, changed = compare(
            self.households, self.accounts, baseline, policy, intervention_year=50
        )
        self.assertEqual(base, changed)

    # ------------------------------------------------------- 任务 1/2/3 契约
    def payload(self, years=50):
        scenario = replace(self.baseline, years=years)
        policy = replace(scenario, rates=(.10, .15, .25, .35, .40))
        intervention = 15 if years > 15 else max(0, years - 1)
        return build_comparison_payload(
            self.households, self.accounts, scenario, policy,
            intervention_year=intervention, grouping=self.fixed_initial,
        )

    def test_contract_carries_metric_objects_and_units(self):
        payload = self.payload()
        self.assertEqual(payload["contractVersion"], "1.0")
        self.assertEqual(payload["units"]["money"], "wan-yuan")
        self.assertEqual(payload["units"]["shares"], "ratio")
        self.assertEqual(payload["units"]["population"], "person")
        self.assertEqual(payload["gdp"]["available"], False)
        self.assertEqual(len(payload["baseline"]), 51)
        self.assertEqual(len(payload["intervention"]), 51)
        self.assertEqual(payload["time"]["snapshotCount"], 51)

        snapshot = payload["baseline"][1]
        for field in ("savings", "totalIncome", "totalNetWealth", "tax"):
            with self.subTest(field=field):
                metric = snapshot[field]
                self.assertEqual(set(metric), {"value", "unit", "available", "reason"})
                self.assertIn(metric["unit"], ("CNY", "CNY/year"))
        self.assertIsInstance(snapshot["totalAssets"], (int, float))

        group = snapshot["groups"][0]
        for field in ("savings", "totalAssets", "netWealth", "taxTotal", "incomeTotal"):
            self.assertIn(group[field]["unit"], ("CNY", "CNY/year"))
        self.assertIn("populationAvailable", group)
        self.assertIn("populationShareAvailable", group)
        self.assertEqual(group["assetsBasis"], "gross_assets")

        for month in payload["baseline"]:
            for entry in month["groups"]:
                if entry["populationAvailable"]:
                    self.assertIsNotNone(entry["population"])
                    self.assertIsNotNone(entry["populationShare"])
                if entry["populationShareAvailable"]:
                    self.assertIsNotNone(entry["populationShare"])

    def test_wealth_basis_is_declared_and_internally_consistent(self):
        payload = self.payload()
        self.assertEqual(payload["time"]["firstSnapshot"], 0)
        snapshot = payload["baseline"][1]
        self.assertEqual(snapshot["wealthBasis"], "net_wealth")
        gross_total = snapshot["totalAssets"]
        net_total = snapshot["totalNetWealthWan"]
        self.assertLessEqual(net_total, gross_total)
        self.assertAlmostEqual(
            sum(entry["netWealthWan"] for entry in snapshot["groups"]), net_total, places=6
        )
        self.assertAlmostEqual(
            sum(entry["grossAssetsWan"] for entry in snapshot["groups"]), gross_total, places=6
        )
        for entry in snapshot["groups"]:
            self.assertEqual(entry["grossAssetsWan"], entry["assets"])
            if entry["wealthShareAvailable"]:
                share = entry["netWealthWan"] / net_total
                self.assertAlmostEqual(entry["wealthShare"], share, places=6)
        # 有负债的家庭组必须体现总资产与净财富的差异
        self.assertTrue(any(
            entry["grossAssetsWan"] > entry["netWealthWan"] for entry in snapshot["groups"]
        ))

    def test_serialized_json_is_strict_and_stable(self):
        baseline = replace(self.baseline, years=3)
        policy = replace(baseline, rates=(.10, .15, .25, .35, .40))
        text = serialize_comparison(
            self.households, self.accounts, baseline, policy,
            intervention_year=1, grouping=self.fixed_initial,
        )
        self.assertNotIn("NaN", text)
        self.assertNotIn("Infinity", text)
        parsed = json.loads(text)
        self.assertEqual(parsed["contractVersion"], "1.0")
        self.assertEqual(len(parsed["baseline"]), 4)


if __name__ == "__main__":
    unittest.main()
