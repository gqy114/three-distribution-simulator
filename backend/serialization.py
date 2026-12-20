"""Versioned aggregate JSON contract for the three shared chart timelines."""

import json
from math import isfinite
from typing import Any, Mapping

from reference.model import GROUPS

from .units import changes, POINTS
from .grouping import GroupingConfig, build_group_history
from .policy_analysis import (
    FundingDetails,
    MetricEffect,
    PolicyAnalysis,
    analyze_policy,
)
from .simulation import Accounts, HouseholdAgent, Scenario, compare, tax_thresholds_for
from .statistics import AnnualStatistics, GroupStatistics, Metric


CONTRACT_VERSION = "1.0"
GROUP_LABELS = {
    "low": "低收入",
    "lower_mid": "中低收入",
    "mid": "中等收入",
    "upper_mid": "中高收入",
    "high": "高收入",
}


def _number(value: float | int | None) -> float | int | None:
    if value is not None:
        try:
            finite = not isinstance(value, bool) and isfinite(value)
        except OverflowError:
            finite = False
        if not finite:
            raise ValueError("JSON contract values must be finite numbers or unavailable")
    return value


def _metric(metric: Metric) -> dict[str, Any]:
    return {
        "value": _number(metric.value),
        "unit": metric.unit,
        "available": metric.available,
        "reason": metric.reason,
    }


def _optional(metric: Metric, divisor: float = 1.0) -> float | None:
    if not metric.available:
        return None
    return _number(metric.value / divisor)


def _group_payload(
    group: GroupStatistics,
    *,
    wealth_shares_visualizable: bool,
) -> dict[str, Any]:
    share = _optional(group.net_wealth_share) if wealth_shares_visualizable else None
    return {
        "code": f"{GROUPS.index(group.group) + 1:02d}",
        "id": group.group,
        "label": GROUP_LABELS[group.group],
        "assets": _optional(group.total_assets, 10000),
        "assetsBasis": "gross_assets",
        "grossAssetsWan": _optional(group.total_assets, 10000),
        "netWealthWan": _optional(group.net_wealth_total, 10000),
        "wealthShare": share,
        "wealthShareAvailable": wealth_shares_visualizable and group.net_wealth_share.available,
        "wealthShareReason": (
            None if wealth_shares_visualizable else "净财富结构不适合饼图展示"
        ),
        "households": _optional(group.weighted_households),
        "sampleHouseholds": group.sample_households,
        "householdShare": _optional(group.household_share),
        "population": _optional(group.population),
        "populationAvailable": group.population.available,
        "populationReason": group.population.reason,
        "populationShare": _optional(group.population_share),
        "populationShareAvailable": group.population_share.available,
        "populationShareReason": group.population_share.reason,
        "incomeTotal": _metric(group.income_total),
        "incomeShare": _metric(group.income_share),
        "savings": _metric(group.savings_total),
        "fixedAssets": _metric(group.fixed_assets_total),
        "totalAssets": _metric(group.total_assets),
        "debt": _metric(group.debt_total),
        "netWealth": _metric(group.net_wealth_total),
        "netWealthShare": _metric(group.net_wealth_share),
        "meanIncome": _metric(group.mean_income),
        "meanNetWealth": _metric(group.mean_net_wealth),
        "taxTotal": _metric(group.tax_total),
        "donationTotal": _metric(group.donation_total),
        "medicalTransferTotal": _metric(group.medical_transfer_total),
        "charityTransferTotal": _metric(group.charity_transfer_total),
    }


def _grouping_payload(snapshot) -> dict[str, Any]:
    return {
        "mode": snapshot.mode,
        "incomeMeasure": snapshot.income_measure,
        "updateTiming": snapshot.update_timing,
        "thresholds": list(snapshot.thresholds) if snapshot.thresholds else None,
        "quantileWeight": snapshot.quantile_weight,
        "tieMethod": snapshot.tie_method,
        "targetShares": list(snapshot.target_shares) if snapshot.target_shares else None,
        "actualShares": list(snapshot.actual_shares),
        "deviations": list(snapshot.deviations) if snapshot.deviations else None,
    }


def _tax_thresholds_payload(scenario, year: int) -> list[float] | None:
    if year < 1 or year > scenario.years or scenario.rules.tax_schedule == "no_redistribution":
        return None
    return [float(value) for value in tax_thresholds_for(scenario, year)]


def _snapshot_payload(statistics: AnnualStatistics, grouping_snapshot,
                      tax_thresholds: list[float] | None = None, *, summary=False) -> dict[str, Any]:
    groups = [
        _group_payload(group, wealth_shares_visualizable=statistics.wealth_shares_visualizable)
        for group in statistics.groups
    ]
    payload = {
        "year": statistics.year,
        "totalAssets": _optional(statistics.total_assets, 10000),
        "totalAssetsBasis": "gross_assets",
        "totalNetWealthWan": _optional(statistics.net_wealth_total, 10000),
        "wealthBasis": "net_wealth",
        "taxThresholds": tax_thresholds,
        "totalHouseholds": _optional(statistics.weighted_households),
        "sampleHouseholds": statistics.sample_households,
        "totalPopulation": _optional(statistics.population),
        "totalNetWealth": _metric(statistics.net_wealth_total),
        "totalIncome": _metric(statistics.income_total),
        "savings": _metric(statistics.savings_total),
        "fixedAssets": _metric(statistics.fixed_assets_total),
        "debt": _metric(statistics.debt_total),
        "consumption": _metric(statistics.consumption_total),
        "tax": _metric(statistics.tax_total),
        "donation": _metric(statistics.donation_total),
        "medicalTransfer": _metric(statistics.medical_transfer_total),
        "charityTransfer": _metric(statistics.charity_transfer_total),
        "wealthShareBasis": "net_wealth",
        "wealthSharesVisualizable": statistics.wealth_shares_visualizable,
        "wealthSharesReason": statistics.wealth_shares_reason,
        "incomeSharesMeaningful": statistics.income_shares_meaningful,
        "incomeSharesReason": statistics.income_shares_reason,
        "grouping": _grouping_payload(grouping_snapshot),
        "groups": groups,
    }
    if summary:
        return payload
    payload["charts"] = {
            "wealth": {
                "year": statistics.year,
                "basis": "net_wealth",
                "denominator": _metric(statistics.net_wealth_total),
                "visualizable": statistics.wealth_shares_visualizable,
                "reason": statistics.wealth_shares_reason,
                "groups": [
                    {
                        "id": group["id"],
                        "code": group["code"],
                        "label": group["label"],
                        "total": group["netWealth"],
                        "share": {
                            "value": group["wealthShare"],
                            "unit": "ratio",
                            "available": group["wealthShareAvailable"],
                            "reason": group["wealthShareReason"],
                        },
                        "rawNetWealthShare": group["netWealthShare"],
                    }
                    for group in groups
                ],
            },
            "population": {
                "year": statistics.year,
                "grouping": _grouping_payload(grouping_snapshot),
                "groups": [
                    {
                        "id": group["id"],
                        "code": group["code"],
                        "label": group["label"],
                        "population": group["population"],
                        "populationShare": group["populationShare"],
                        "households": group["households"],
                        "householdShare": group["householdShare"],
                    }
                    for group in groups
                ],
            },
        }
    return payload


def _effect_payload(effect: MetricEffect) -> dict[str, Any]:
    return {
        "baseline": _metric(effect.baseline),
        "intervention": _metric(effect.intervention),
        "effect": _metric(effect.effect),
        **changes(effect.baseline,effect.intervention,effect.effect.unit==POINTS),
    }


def _policy_effects_payload(analysis: PolicyAnalysis, summary=False) -> dict[str, Any]:
    if summary:
        return {"current_group":[{"year":a.year, "groups":[
            {"group":item.group, "meanIncome":_effect_payload(item.mean_income),
             "meanNetWealth":_effect_payload(item.mean_net_wealth),
             "netWealthSharePp":_effect_payload(item.net_wealth_share)}
            for item in a.by_current_group]} for a in analysis.effects]}
    output = {"initial_group": [], "current_group": []}
    for annual in analysis.effects:
        year_data = {"year": annual.year}
        for key, group_effects in (
            ("initial_group", annual.by_initial_group),
            ("current_group", annual.by_current_group),
        ):
            year_data[key] = [
                {
                    "group": item.group,
                    "netWealthTotal": _effect_payload(item.net_wealth_total),
                    "meanIncome": _effect_payload(item.mean_income),
                    "meanNetWealth": _effect_payload(item.mean_net_wealth),
                    "netWealthSharePp": _effect_payload(item.net_wealth_share),
                    "populationSharePp": _effect_payload(item.population_share),
                    "taxTotal": _effect_payload(item.tax_total),
                    "donationTotal": _effect_payload(item.donation_total),
                    "medicalTransferTotal": _effect_payload(item.medical_transfer_total),
                    "charityTransferTotal": _effect_payload(item.charity_transfer_total),
                }
                for item in group_effects
            ]
        output["initial_group"].append({
            "year": annual.year, "groups": year_data["initial_group"],
        })
        output["current_group"].append({
            "year": annual.year, "groups": year_data["current_group"],
        })
    return output


def _funding_payload(details: FundingDetails) -> dict[str, Any]:
    eligible = details.eligible_weight
    required = details.medical_demand.value
    paid = details.medical_actual_payment.value

    def average(total):
        return _metric(
            Metric(total / eligible, "CNY/household/year")
            if eligible
            else Metric.unavailable("CNY/household/year", "无符合资格的低收入家庭")
        )

    return {
        "year": details.year,
        "government": {
            "taxTotal": _metric(details.government_tax_total),
            "newMedicalAllocation": _metric(details.medical_new_allocation),
            "medicalOpeningBalance": _metric(details.medical_opening_balance),
            "medicalAvailableFunds": _metric(details.medical_available_funds),
            "medicalDemand": _metric(details.medical_demand),
            "perEligibleHousehold": average(paid),
            "paymentCoverage": _metric(
                Metric(paid / required, "ratio")
                if required
                else Metric.unavailable("ratio", "应发金额为零或未配置")
            ),
            "medicalActualPayment": _metric(details.medical_actual_payment),
            "medicalRecipientHouseholds": details.medical_recipient_households,
            "medicalRecipientWeight": _metric(details.medical_recipient_weight),
            "medicalShortfall": _metric(details.medical_shortfall),
            "medicalClosingBalance": _metric(details.medical_closing_balance),
            "otherGovernmentClosingBalance": _metric(
                details.other_government_closing_balance
            ),
        },
        "charity": {
            "openingBalance": _metric(details.charity_opening_balance),
            "newDonations": _metric(details.charity_donations),
            "perEligibleHousehold": average(details.charity_household_transfers.value),
            "householdTransfers": _metric(details.charity_household_transfers),
            "otherSupportedExpenses": _metric(details.charity_other_supported_expenses),
            "closingBalance": _metric(details.charity_closing_balance),
        },
    }


def _diagnostic_payload(item) -> dict[str, Any]:
    evidence = {
        key: value if isinstance(value, bool) else
        _number(value) if isinstance(value, (int, float)) else value
        for key, value in item.evidence.items()
    }
    return {
        "code": item.code,
        "severity": item.severity,
        "year": item.year,
        "message": item.message,
        "evidence": evidence,
    }


def build_comparison_payload(
    initial_households: tuple[HouseholdAgent, ...],
    initial_accounts: Accounts,
    baseline: Scenario,
    policy: Scenario,
    *,
    intervention_year: int,
    grouping: GroupingConfig,
    initial_incomes: Mapping[str, float] | None = None,
) -> dict[str, Any]:
    """Run the two scenarios and return aggregate-only data for all three charts."""
    baseline_results, intervention_results = compare(
        initial_households, initial_accounts, baseline, policy,
        intervention_year=intervention_year,
    )
    return comparison_from_paths(initial_households, initial_accounts, baseline, policy,
                                 baseline_results, intervention_results, intervention_year,
                                 grouping, initial_incomes)


def comparison_from_paths(initial_households, initial_accounts, baseline, policy,
                          baseline_results, intervention_results, intervention_year,
                          grouping, initial_incomes, history_out=None, *, summary=False):
    baseline_groups = build_group_history(
        initial_households, baseline_results, grouping, initial_incomes=initial_incomes
    )
    intervention_groups = build_group_history(
        initial_households, intervention_results, grouping, initial_incomes=initial_incomes
    )
    if history_out is not None:
        history_out.extend((baseline_groups,intervention_groups))
    analysis = analyze_policy(
        initial_households, initial_accounts, baseline_results, intervention_results,
        baseline, policy, intervention_year=intervention_year, grouping=grouping,
        initial_incomes=initial_incomes, histories=(baseline_groups,intervention_groups), summary=summary,
    )
    baseline_timeline = [
        _snapshot_payload(
            stat, group, _tax_thresholds_payload(baseline, stat.year), summary=summary)
        for stat, group in zip(analysis.baseline_statistics, baseline_groups)
    ]
    intervention_timeline = [
        _snapshot_payload(
            stat, group,
            _tax_thresholds_payload(
                baseline if stat.year <= intervention_year else policy, stat.year), summary=summary)
        for stat, group in zip(analysis.intervention_statistics, intervention_groups)
    ]
    if baseline.years == 50 and (
        len(baseline_timeline) != 51 or len(intervention_timeline) != 51
    ):
        raise ArithmeticError("50-year contract must contain 51 snapshots")
    return {
        "contractVersion": CONTRACT_VERSION,
        "units": {
            "money": "wan-yuan",
            "shares": "ratio",
            "taxRates": "ratio",
            "households": "household",
            "population": "person",
            "policyShareEffects": "percentage_point",
        },
        "time": {
            "firstSnapshot": 0,
            "lastSnapshot": baseline.years,
            "snapshotCount": baseline.years + 1,
            "yearZero": "initial_state_no_annual_flows",
            "annualSnapshots": "year_end",
            "backendInterventionYear": intervention_year,
            "backendInterventionSemantics": (
                "snapshots with year <= intervention_year follow baseline rules; "
                "the first eligible year-end snapshot is intervention_year + 1"
            ),
            "frontendInterventionYearMapping": (
                "use the same reference year; do not subtract or add another year"
            ),
        },
        "groupDefinitions": [
            {"id": group, "code": f"{index:02d}", "label": GROUP_LABELS[group]}
            for index, group in enumerate(GROUPS, start=1)
        ],
        "totalIndicator": {
            "id": "household_total_assets",
            "label": "家庭总资产",
            "definition": "家庭储蓄与固定资产之和，不扣除负债",
            "unit": "wan-yuan",
        },
        "gdp": {
            "available": False,
            "value": None,
            "unit": None,
            "reason": "模型未建立 GDP 指标，不以家庭资产或收入替代",
        },
        "initialAccounts": {
            "medical": _metric(Metric(initial_accounts.medical, "CNY")),
            "government": _metric(Metric(initial_accounts.government, "CNY")),
            "charity": _metric(Metric(initial_accounts.charity, "CNY")),
        },
        "baseline": baseline_timeline,
        "intervention": intervention_timeline,
        "policyEffects": _policy_effects_payload(analysis,summary),
        "funding": {
            "baseline": [_funding_payload(item) for item in analysis.baseline_funding_details],
            "intervention": [
                _funding_payload(item) for item in analysis.intervention_funding_details
            ],
        },
        "diagnostics": [_diagnostic_payload(item) for item in analysis.diagnostics],
    }


def serialize_comparison(
    initial_households: tuple[HouseholdAgent, ...],
    initial_accounts: Accounts,
    baseline: Scenario,
    policy: Scenario,
    *,
    intervention_year: int,
    grouping: GroupingConfig,
    initial_incomes: Mapping[str, float] | None = None,
) -> str:
    payload = build_comparison_payload(
        initial_households, initial_accounts, baseline, policy,
        intervention_year=intervention_year, grouping=grouping,
        initial_incomes=initial_incomes,
    )
    return json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
