import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from backend.grouping import (
    GroupingConfig,
    GroupSnapshot,
    HouseholdGrouping,
    assign_groups,
    build_group_history,
    mobility_between,
)
from backend.importers import HouseholdDataError, load_households_csv, load_households_json
from backend.policy_analysis import analyze_policy, government_and_charity_details
from backend.serialization import build_comparison_payload, serialize_comparison
from backend.simulation import Accounts, HouseholdAgent, Rules, Scenario, compare, simulate
from backend.statistics import aggregate_result, aggregate_snapshot
from reference.model import GROUPS


class BackendPhase2Tests(unittest.TestCase):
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
        self.baseline = Scenario(3, self.rules, self.rates, 0, lambda _household, _year: 10)
        self.accounts = Accounts(10000, 2000, 500)
        self.fixed_initial = GroupingConfig(
            "fixed_initial", "annual_income", "each_snapshot"
        )

    def test_weighted_aggregates_reconcile_and_year_zero_flows_are_unavailable(self):
        initial = aggregate_snapshot(0, self.households, debt_half_width=0)
        self.assertAlmostEqual(initial.weighted_households.value, 6)
        self.assertAlmostEqual(initial.population.value, 13)
        self.assertFalse(initial.income_total.available)
        self.assertIn("初始快照", initial.tax_total.reason)

        result, = simulate(self.households, self.accounts, replace(self.baseline, years=1))
        annual = aggregate_result(result, debt_half_width=0)
        self.assertAlmostEqual(sum(group.net_wealth_total.value for group in annual.groups),
                               annual.net_wealth_total.value)
        self.assertAlmostEqual(sum(group.population.value for group in annual.groups),
                               annual.population.value)
        self.assertAlmostEqual(sum(group.income_total.value for group in annual.groups),
                               annual.income_total.value)
        self.assertAlmostEqual(sum(group.net_wealth_share.value for group in annual.groups), 1)
        self.assertEqual(annual.sample_households, 5)

    def test_missing_annual_flows_are_unavailable_not_zero(self):
        missing = aggregate_snapshot(1, self.households, debt_half_width=0)
        for metric in (
            missing.income_total,
            missing.consumption_total,
            missing.tax_total,
            missing.donation_total,
            missing.medical_transfer_total,
            missing.charity_transfer_total,
        ):
            self.assertFalse(metric.available)
            self.assertIsNone(metric.value)
            self.assertIn("缺少", metric.reason)
        self.assertTrue(all(not group.tax_total.available for group in missing.groups))
        self.assertFalse(missing.income_shares_meaningful)
        self.assertIn("缺少", missing.income_shares_reason)

        result, = simulate(self.households, self.accounts, replace(self.baseline, years=1))
        partial_rows = (
            replace(result.households[0], tax=None),
            *result.households[1:],
        )
        partial = aggregate_result(replace(result, households=partial_rows), debt_half_width=0)
        self.assertFalse(partial.tax_total.available)
        self.assertIsNone(partial.tax_total.value)
        self.assertIn("缺少", partial.tax_total.reason)

    def test_zero_and_negative_wealth_denominators_are_unavailable_not_zero_shares(self):
        zero = tuple(replace(household, savings=0, fixed_assets=0)
                     for household in self.households[:1])
        initial = aggregate_snapshot(0, zero, debt_half_width=0)
        self.assertFalse(initial.groups[0].net_wealth_share.available)
        self.assertIsNone(initial.groups[0].net_wealth_share.value)
        self.assertFalse(initial.wealth_shares_visualizable)

        result, = simulate(self.households, self.accounts, replace(self.baseline, years=1))
        negative_rows = tuple(replace(row, wealth=-1) for row in result.households)
        negative = aggregate_result(replace(result, households=negative_rows), debt_half_width=0)
        self.assertFalse(negative.groups[0].net_wealth_share.available)
        self.assertIn("总净财富非正", negative.groups[0].net_wealth_share.reason)

        mixed_rows = tuple(
            replace(row, wealth=-1 if row.household.group == "low" else 1000)
            for row in result.households
        )
        mixed = aggregate_result(replace(result, households=mixed_rows), debt_half_width=0)
        self.assertGreater(mixed.net_wealth_total.value, 0)
        self.assertFalse(mixed.wealth_shares_visualizable)
        self.assertTrue(all(not group.net_wealth_share.available for group in mixed.groups))

    def test_empty_groups_and_zero_income_denominator_are_explicit(self):
        one = self.households[:1]
        result, = simulate(one, self.accounts, replace(self.baseline, years=1))
        annual = aggregate_result(result, debt_half_width=0)
        empty = annual.groups[GROUPS.index("high")]
        self.assertEqual(empty.sample_households, 0)
        self.assertEqual(empty.weighted_households.value, 0)
        self.assertEqual(empty.income_total.value, 0)
        self.assertFalse(empty.mean_income.available)
        zero_income = tuple(replace(row, income=0) for row in result.households)
        zero_result = aggregate_result(replace(result, households=zero_income), debt_half_width=0)
        self.assertFalse(zero_result.groups[0].income_share.available)
        all_result, = simulate(self.households, self.accounts, replace(self.baseline, years=1))
        mixed_income = tuple(
            replace(row, income=-1 if row.household.group == "low" else 100)
            for row in all_result.households
        )
        mixed_result = aggregate_result(
            replace(all_result, households=mixed_income), debt_half_width=0
        )
        self.assertGreater(mixed_result.income_total.value, 0)
        self.assertFalse(mixed_result.income_shares_meaningful)
        self.assertTrue(all(not group.income_share.available for group in mixed_result.groups))

        empty_snapshot = aggregate_snapshot(0, (), debt_half_width=0)
        self.assertEqual(empty_snapshot.population.value, 0)
        self.assertFalse(empty_snapshot.groups[0].population_share.available)

    def test_threshold_boundaries_require_and_respect_tie_policy(self):
        incomes = {household.id: 60 for household in self.households}
        with self.assertRaisesRegex(ValueError, "tie_method"):
            assign_groups(self.households, incomes, GroupingConfig(
                "fixed_threshold", "annual_income", "each_snapshot",
                thresholds=(30, 60, 100, 200),
            ))
        lower, _, _, _ = assign_groups(
            self.households, incomes,
            GroupingConfig("fixed_threshold", "annual_income", "each_snapshot",
                           thresholds=(30, 60, 100, 200), tie_method="lower"),
        )
        upper, _, _, _ = assign_groups(
            self.households, incomes,
            GroupingConfig("fixed_threshold", "annual_income", "each_snapshot",
                           thresholds=(30, 60, 100, 200), tie_method="upper"),
        )
        self.assertEqual(set(lower.values()), {"lower_mid"})
        self.assertEqual(set(upper.values()), {"mid"})

    def test_weighted_quantile_keeps_equal_income_households_together_and_reports_deviation(self):
        config = GroupingConfig(
            "weighted_quantile", "annual_income", "each_snapshot",
            target_shares=(.15, .25, .30, .20, .10),
            quantile_weight="population",
            tie_method="upper",
        )
        incomes = {household.id: index // 2 for index, household in enumerate(self.households)}
        assignments, targets, actual, deviations = assign_groups(self.households, incomes, config)
        self.assertEqual(assignments["h1"], assignments["h2"])
        self.assertEqual(assignments["h3"], assignments["h4"])
        self.assertEqual(targets, config.target_shares)
        self.assertAlmostEqual(sum(actual), 1)
        self.assertTrue(any(abs(value) > 1e-9 for value in deviations))
        with self.assertRaisesRegex(ValueError, "sum to 1"):
            assign_groups(self.households, incomes, replace(config, target_shares=(.21,) * 5))

    def test_dynamic_grouping_does_not_change_simulation_households(self):
        scenario = replace(self.baseline, years=2)
        results = simulate(self.households, self.accounts, scenario)
        config = GroupingConfig(
            "fixed_threshold", "annual_income", "each_snapshot",
            thresholds=(25, 50, 100, 200), tie_method="upper",
        )
        history = build_group_history(self.households, results, config, initial_incomes={
            household.id: household.labor0 for household in self.households
        })
        self.assertEqual(len(history), 3)
        self.assertEqual(results, simulate(self.households, self.accounts, scenario))
        self.assertEqual({row.initial_group for row in history[-1].households},
                         {household.group for household in self.households})

    def test_mobility_matrix_uses_stable_ids_and_reconciles_weighted_people(self):
        initial = GroupSnapshot(
            0, tuple(HouseholdGrouping(h.id, h.group, h.group) for h in self.households),
            None, (.4, .3, .2, .1, 0), None,
            "fixed_initial", "annual_income", "each_snapshot", None, None, None,
        )
        moved = GroupSnapshot(
            1, tuple(HouseholdGrouping(
                h.id, h.group,
                {"h1": "mid", "h2": "low", "h3": "mid", "h4": "high", "h5": "upper_mid"}[h.id],
            ) for h in self.households),
            None, (.2, 0, .4, .2, .2), None,
            "fixed_threshold", "annual_income", "each_snapshot", (10, 20, 30, 40),
            None, "upper",
        )
        matrix = mobility_between((initial, moved), self.households, 0, 1)
        self.assertEqual(len(matrix.weighted_households), 5)
        self.assertAlmostEqual(sum(map(sum, matrix.weighted_households)), 6)
        self.assertAlmostEqual(sum(map(sum, matrix.weighted_population)), 13)
        self.assertGreater(matrix.upward_households, 0)
        self.assertGreater(matrix.downward_households, 0)
        self.assertAlmostEqual(
            matrix.upward_households + matrix.downward_households + matrix.unchanged_households,
            matrix.weighted_household_total,
        )
        fixed_matrix = mobility_between((initial, initial), self.households, 0, 0)
        self.assertEqual(fixed_matrix.upward_households, 0)
        self.assertEqual(fixed_matrix.downward_households, 0)
        self.assertAlmostEqual(
            sum(fixed_matrix.weighted_households[i][i] for i in range(5)),
            fixed_matrix.weighted_household_total,
        )

    def test_policy_effects_are_zero_for_identical_paths_and_use_percentage_points(self):
        scenario = replace(self.baseline, years=3)
        base, intervention = compare(
            self.households, self.accounts, scenario, scenario, intervention_year=1
        )
        analysis = analyze_policy(
            self.households, self.accounts, base, intervention, scenario, scenario,
            intervention_year=1, grouping=self.fixed_initial,
        )
        self.assertEqual(len(analysis.effects), 4)
        self.assertEqual(analysis.effects[0].year, 0)
        for annual in analysis.effects:
            for group_effect in annual.by_initial_group:
                self.assertEqual(group_effect.net_wealth_total.effect.value, 0)
                self.assertEqual(group_effect.net_wealth_share.effect.unit, "percentage_point")
                self.assertEqual(group_effect.net_wealth_share.effect.value, 0)
        self.assertEqual(len(analysis.baseline_funding_details), 3)
        self.assertEqual(len(analysis.intervention_funding_details), 3)

    def test_pre_intervention_effects_and_50_year_contract(self):
        scenario = replace(self.baseline, years=50)
        payload = build_comparison_payload(
            self.households, self.accounts, scenario, scenario,
            intervention_year=15, grouping=self.fixed_initial,
        )
        self.assertEqual(len(payload["baseline"]), 51)
        self.assertEqual(len(payload["intervention"]), 51)
        self.assertEqual(len(payload["policyEffects"]["initial_group"]), 51)
        self.assertEqual(payload["baseline"][0]["year"], 0)
        self.assertFalse(payload["baseline"][0]["tax"]["available"])
        self.assertEqual(payload["baseline"][0]["tax"]["value"], None)
        for year in range(16):
            self.assertEqual(payload["baseline"][year], payload["intervention"][year])
        for annual in payload["policyEffects"]["initial_group"]:
            for group in annual["groups"]:
                self.assertEqual(group["netWealthTotal"]["effect"]["value"], 0)
        self.assertFalse(payload["gdp"]["available"])
        self.assertEqual(payload["units"]["money"], "wan-yuan")
        for baseline, intervention in zip(payload["baseline"], payload["intervention"]):
            baseline_shares = [group["wealthShare"] for group in baseline["groups"]]
            chart_shares = [
                group["share"]["value"] for group in baseline["charts"]["wealth"]["groups"]
            ]
            self.assertEqual(baseline_shares, chart_shares)
            self.assertEqual(baseline["charts"]["population"]["year"], baseline["year"])
            self.assertEqual(intervention["charts"]["population"]["year"], intervention["year"])
        encoded = serialize_comparison(
            self.households, self.accounts, scenario, scenario,
            intervention_year=15, grouping=self.fixed_initial,
        )
        self.assertEqual(json.loads(encoded)["contractVersion"], "1.0")
        self.assertNotIn("NaN", encoded)
        self.assertNotIn("Infinity", encoded)

    def test_funding_details_reconcile_and_report_shortfall(self):
        scenario = replace(self.baseline, years=1)
        result, = simulate(self.households, Accounts(0, 0, 0), scenario)
        details = government_and_charity_details(
            result, Accounts(0, 0, 0), medical_standard=100000,
        )
        self.assertGreater(details.medical_shortfall.value, 0)
        self.assertAlmostEqual(
            details.medical_opening_balance.value
            + details.medical_new_allocation.value
            - details.medical_actual_payment.value,
            details.medical_closing_balance.value,
        )
        self.assertAlmostEqual(
            details.charity_opening_balance.value
            + details.charity_donations.value
            - details.charity_household_transfers.value,
            details.charity_closing_balance.value,
        )

    def test_diagnostics_identify_no_donors_and_changed_tax_bracket_not_reached(self):
        sample = self.households[:4]
        baseline = replace(self.baseline, years=2)
        policy = replace(baseline, rates=(.05, .10, .20, .30, .36))
        base, intervention = compare(
            sample, self.accounts, baseline, policy, intervention_year=0
        )
        analysis = analyze_policy(
            sample, self.accounts, base, intervention, baseline, policy,
            intervention_year=0, grouping=self.fixed_initial,
        )
        codes = {item.code for item in analysis.diagnostics}
        self.assertIn("no_eligible_donors", codes)
        self.assertIn("income_outside_changed_brackets", codes)
        self.assertIn("parameter_no_effect", codes)

    def test_diagnostics_report_pre_intervention_and_fully_reallocated_standard(self):
        baseline_rules = replace(self.rules, medical_surplus="redistribute_low")
        baseline = replace(self.baseline, years=2, rules=baseline_rules)
        policy = replace(
            baseline,
            rules=replace(baseline_rules, medical_standard=2000),
        )
        opening = Accounts(100000, 0, 0)
        base, intervention = compare(
            self.households, opening, baseline, policy, intervention_year=1
        )
        analysis = analyze_policy(
            self.households, opening, base, intervention, baseline, policy,
            intervention_year=1, grouping=self.fixed_initial,
        )
        codes = {(item.code, item.year) for item in analysis.diagnostics}
        self.assertIn(("before_intervention", 1), codes)
        self.assertIn(("medical_standard_neutralized", 2), codes)

    def test_diagnostics_report_no_eligible_recipients(self):
        high_only = self.households[-1:]
        baseline = replace(self.baseline, years=1)
        policy = replace(baseline, rates=(.04, *self.rates[1:]))
        base, intervention = compare(
            high_only, self.accounts, baseline, policy, intervention_year=0
        )
        analysis = analyze_policy(
            high_only, self.accounts, base, intervention, baseline, policy,
            intervention_year=0, grouping=self.fixed_initial,
        )
        self.assertIn("no_eligible_recipients", {item.code for item in analysis.diagnostics})

    def test_diagnostics_track_donation_amount_without_result_change(self):
        baseline = replace(
            self.baseline, years=2, intensity=0,
            donation_amount=lambda _household, _year: 10,
        )
        policy = replace(
            baseline,
            donation_amount=lambda _household, _year: 20,
        )
        base, intervention = compare(
            self.households, self.accounts, baseline, policy, intervention_year=0
        )
        analysis = analyze_policy(
            self.households, self.accounts, base, intervention, baseline, policy,
            intervention_year=0, grouping=self.fixed_initial,
        )
        matching = [
            item for item in analysis.diagnostics
            if item.code == "parameter_no_effect"
            and item.evidence["parameter"] == "donation_amount"
        ]
        self.assertEqual({item.year for item in matching}, {1, 2})

    def test_diagnostics_track_dynamic_tax_threshold_without_result_change(self):
        fixed = (30, 60, 100, 250)
        changed = (30, 60, 100, 300)
        baseline = replace(
            self.baseline,
            years=2,
            tax_threshold_schedule={1: fixed, 2: fixed},
        )
        policy = replace(
            baseline,
            tax_threshold_schedule={1: changed, 2: changed},
        )
        base, intervention = compare(
            self.households, self.accounts, baseline, policy, intervention_year=0
        )
        analysis = analyze_policy(
            self.households, self.accounts, base, intervention, baseline, policy,
            intervention_year=0, grouping=self.fixed_initial,
        )
        matching = [
            item for item in analysis.diagnostics
            if item.code == "parameter_no_effect"
            and item.evidence["parameter"] == "tax_threshold_schedule"
        ]
        self.assertEqual({item.year for item in matching}, {1, 2})

    def test_csv_json_import_and_field_line_errors(self):
        csv_text = (
            "household_id,initial_group,people,weight,labor0,savings,fixed_assets,epsilon\n"
            "a,low,2,1.5,100,20,40,0\n"
        )
        json_text = '[\n  {"household_id":"a","initial_group":"low","people":2,'
        json_text += '"weight":1.5,"labor0":100,"savings":20,"fixed_assets":40,"epsilon":0}\n]'
        with tempfile.TemporaryDirectory() as folder:
            csv_path = Path(folder) / "households.csv"
            json_path = Path(folder) / "households.json"
            csv_path.write_text(csv_text, encoding="utf-8")
            json_path.write_text(json_text, encoding="utf-8")
            from_csv = load_households_csv(csv_path, debt_half_width=0)
            from_json = load_households_json(json_path, debt_half_width=0)
            self.assertEqual(from_csv, from_json)
            bad_path = Path(folder) / "bad.json"
            bad_path.write_text('[\n {"household_id":"a","initial_group":"low"}\n]', encoding="utf-8")
            with self.assertRaisesRegex(HouseholdDataError, r"line 2, field people"):
                load_households_json(bad_path, debt_half_width=0)

    def test_import_rejects_duplicate_ids_invalid_weights_and_ineligible_debt(self):
        record = {
            "household_id": "a", "initial_group": "low", "people": 1,
            "weight": 1, "labor0": 0, "savings": 0, "fixed_assets": 0, "epsilon": 0,
        }
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "households.json"
            path.write_text(json.dumps([record, record]), encoding="utf-8")
            with self.assertRaisesRegex(HouseholdDataError, "must be unique"):
                load_households_json(path, debt_half_width=0)
            record["weight"] = 0
            path.write_text(json.dumps([record]), encoding="utf-8")
            with self.assertRaisesRegex(HouseholdDataError, "weight"):
                load_households_json(path, debt_half_width=0)
            record["weight"] = 1
            record["epsilon"] = .01
            path.write_text(json.dumps([record]), encoding="utf-8")
            with self.assertRaisesRegex(HouseholdDataError, "epsilon"):
                load_households_json(path, debt_half_width=.02)

    def test_dynamic_grouping_requires_explicit_parameters(self):
        with self.assertRaisesRegex(ValueError, "four explicit"):
            assign_groups(self.households, {h.id: h.labor0 for h in self.households},
                          GroupingConfig("fixed_threshold", "annual_income", "each_snapshot"))
        with self.assertRaisesRegex(ValueError, "income_measure"):
            GroupingConfig("fixed_initial", "", "each_snapshot").check()


if __name__ == "__main__":
    unittest.main()
