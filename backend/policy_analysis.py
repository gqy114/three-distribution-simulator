"""Policy effects, account ledgers, and evidence-based sensitivity diagnostics."""

from dataclasses import dataclass
from math import fsum, isclose, isfinite
from typing import Mapping

from reference.model import GROUPS

from .units import POINTS, PERCENT_SCALE
from .grouping import GroupingConfig, build_group_history
from .simulation import (
    Accounts,
    AnnualResult,
    HouseholdAgent,
    Scenario,
    tax_thresholds_for,
)
from .statistics import AnnualStatistics, Metric, aggregate_snapshot


@dataclass(frozen=True)
class MetricEffect:
    baseline: Metric
    intervention: Metric
    effect: Metric


@dataclass(frozen=True)
class GroupPolicyEffect:
    group: str
    net_wealth_total: MetricEffect
    mean_income: MetricEffect
    mean_net_wealth: MetricEffect
    net_wealth_share: MetricEffect
    population_share: MetricEffect
    tax_total: MetricEffect
    donation_total: MetricEffect
    medical_transfer_total: MetricEffect
    charity_transfer_total: MetricEffect


@dataclass(frozen=True)
class AnnualPolicyEffect:
    year: int
    by_initial_group: tuple[GroupPolicyEffect, ...]
    by_current_group: tuple[GroupPolicyEffect, ...]


@dataclass(frozen=True)
class FundingDetails:
    year: int
    government_tax_total: Metric
    medical_new_allocation: Metric
    medical_opening_balance: Metric
    medical_available_funds: Metric
    medical_demand: Metric
    medical_actual_payment: Metric
    medical_recipient_households: int
    medical_recipient_weight: Metric
    medical_shortfall: Metric
    medical_closing_balance: Metric
    other_government_closing_balance: Metric
    charity_opening_balance: Metric
    charity_donations: Metric
    charity_household_transfers: Metric
    charity_other_supported_expenses: Metric
    charity_closing_balance: Metric
    eligible_weight: float = 0.0


@dataclass(frozen=True)
class Diagnostic:
    code: str
    severity: str
    year: int | None
    message: str
    evidence: Mapping[str, float | int | str | bool | None]


@dataclass(frozen=True)
class PolicyAnalysis:
    effects: tuple[AnnualPolicyEffect, ...]
    baseline_statistics: tuple[AnnualStatistics, ...]
    intervention_statistics: tuple[AnnualStatistics, ...]
    diagnostics: tuple[Diagnostic, ...]
    baseline_funding_details: tuple[FundingDetails, ...]
    intervention_funding_details: tuple[FundingDetails, ...]


def _effect(before: Metric, after: Metric, *, unit: str, multiplier: float = 1.0) -> MetricEffect:
    if not before.available or not after.available:
        reason = before.reason if not before.available else after.reason
        missing = Metric.unavailable(unit, reason or "比较数据不可用")
        return MetricEffect(before, after, missing)
    value = (after.value - before.value) * multiplier
    if not isfinite(value):
        raise ValueError(f"non-finite policy effect for {unit}")
    return MetricEffect(before, after, Metric(value, unit))


def _group_effects(
    baseline: AnnualStatistics,
    intervention: AnnualStatistics,
) -> tuple[GroupPolicyEffect, ...]:
    before = {item.group: item for item in baseline.groups}
    after = {item.group: item for item in intervention.groups}
    return tuple(
        GroupPolicyEffect(
            group,
            _effect(before[group].net_wealth_total, after[group].net_wealth_total, unit="CNY"),
            _effect(before[group].mean_income, after[group].mean_income,
                    unit="CNY/household/year"),
            _effect(before[group].mean_net_wealth, after[group].mean_net_wealth,
                    unit="CNY/household"),
            _effect(before[group].net_wealth_share, after[group].net_wealth_share,
                    unit=POINTS, multiplier=PERCENT_SCALE),
            _effect(before[group].population_share, after[group].population_share,
                    unit=POINTS, multiplier=PERCENT_SCALE),
            _effect(before[group].tax_total, after[group].tax_total, unit="CNY/year"),
            _effect(before[group].donation_total, after[group].donation_total, unit="CNY/year"),
            _effect(before[group].medical_transfer_total, after[group].medical_transfer_total,
                    unit="CNY/year"),
            _effect(before[group].charity_transfer_total, after[group].charity_transfer_total,
                    unit="CNY/year"),
        )
        for group in GROUPS
    )


def _path_statistics(
    initial_households: tuple[HouseholdAgent, ...],
    results: tuple[AnnualResult, ...],
    debt_half_width: float,
    current_by_year: Mapping[int, Mapping[str, str]],
    prefix=(),
) -> tuple[AnnualStatistics, ...]:
    initial = prefix[0] if prefix else aggregate_snapshot(
        0, initial_households, debt_half_width=debt_half_width,
        group_assignments=current_by_year[0],
    )
    annual = tuple(
        aggregate_snapshot(
            result.year, result.households, debt_half_width=debt_half_width,
            group_assignments=current_by_year[result.year],
        )
        for result in results[max(0,len(prefix)-1):]
    )
    return (initial, *prefix[1:], *annual)


def government_and_charity_details(
    result: AnnualResult,
    opening_accounts: Accounts,
    *,
    medical_standard: float | None,
    eligibility_group: str = "low",
) -> FundingDetails:
    if medical_standard is not None and (
        not isfinite(medical_standard) or medical_standard < 0
    ):
        raise ValueError("medical_standard must be finite and non-negative")
    if eligibility_group not in GROUPS:
        raise ValueError(f"invalid eligibility group: {eligibility_group}")
    rows = result.households
    from .vector import Columns,total
    if isinstance(rows,Columns):
        tax_total, donation_total,medical_paid,charity_paid=map(rows.sum,("tax","donation","medical","charity"))
        eligible_weight=total(rows.sample.weight[rows.sample.groups[eligibility_group]])
        receiving=rows.fields["medical"]>0
        recipient_count=int(receiving.sum())
        recipient_weight=total(rows.sample.weight[receiving])
    else:
        tax_total = fsum(row.household.weight * row.tax for row in rows)
        donation_total = fsum(row.household.weight * row.donation for row in rows)
        medical_paid = fsum(row.household.weight * row.medical for row in rows)
        charity_paid = fsum(row.household.weight * row.charity for row in rows)
        eligible = tuple(row for row in rows if row.household.group == eligibility_group)
        eligible_weight = fsum(row.household.weight for row in eligible)
        recipient_count=sum(row.medical>0 for row in rows)
        recipient_weight=fsum(row.household.weight for row in rows if row.medical>0)
    demand = medical_standard * eligible_weight if medical_standard is not None else None
    new_allocation = 0.10 * tax_total
    available = opening_accounts.medical + new_allocation
    shortfall = max(0.0, demand - available) if demand is not None else None
    checks = (
        (opening_accounts.medical + new_allocation - medical_paid,
         result.accounts.medical, "medical account"),
        (opening_accounts.government + 0.90 * tax_total,
         result.accounts.government, "government account"),
        (opening_accounts.charity + donation_total - charity_paid,
         result.accounts.charity, "charity account"),
    )
    for expected, actual, label in checks:
        if not isclose(expected, actual, rel_tol=1e-12, abs_tol=1e-6):
            raise ArithmeticError(f"{label} does not reconcile")
    return FundingDetails(
        result.year,
        Metric(tax_total, "CNY/year"),
        Metric(new_allocation, "CNY/year"),
        Metric(opening_accounts.medical, "CNY"),
        Metric(available, "CNY"),
        Metric(demand, "CNY/year") if demand is not None else
        Metric.unavailable("CNY/year", "当前规则未配置社保医保标准"),
        Metric(medical_paid, "CNY/year"),
        recipient_count,
        Metric(recipient_weight,"household"),
        Metric(shortfall, "CNY/year") if shortfall is not None else
        Metric.unavailable("CNY/year", "当前规则未配置社保医保标准"),
        Metric(result.accounts.medical, "CNY"),
        Metric(result.accounts.government, "CNY"),
        Metric(opening_accounts.charity, "CNY"),
        Metric(donation_total, "CNY/year"),
        Metric(charity_paid, "CNY/year"),
        Metric(0.0, "CNY/year"),
        Metric(result.accounts.charity, "CNY"),
        eligible_weight,
    )


def _changed_parameters(baseline, policy, year, before, after):
    """比较实际记录的逐户基准额，诊断不再次调用外部函数。"""
    changed = [k for k in vars(baseline.rules) if k != "thresholds"
               and getattr(baseline.rules,k) != getattr(policy.rules,k)]
    if "spending_fraction" in changed:
        from .consumption import consumption_fraction
        if all(consumption_fraction(baseline.rules,g)==consumption_fraction(policy.rules,g) for g in GROUPS):
            changed.remove("spending_fraction")
    if tuple(baseline.rates) != tuple(policy.rates):
        changed.append("rates")
    if baseline.intensity != policy.intensity:
        changed.append("intensity")
    if tuple(tax_thresholds_for(baseline,year) or ()) != tuple(tax_thresholds_for(policy,year) or ()):
        changed.append("tax_threshold_schedule" if any(
            x.tax_threshold_schedule is not None for x in (baseline,policy)) else "thresholds")
    if baseline.donation_amount is not policy.donation_amount and dict(before.donor_bases) != dict(after.donor_bases):
        changed.append("donation_amount")
    return tuple(changed)


def _sum_field(result: AnnualResult, field: str) -> float:
    from .vector import Columns
    if isinstance(result.households,Columns):return result.households.sum(field)
    return fsum(row.household.weight * getattr(row, field) for row in result.households)


def _field_unchanged(before: AnnualResult, after: AnnualResult, field: str) -> bool:
    from .vector import Columns
    if isinstance(before.households,Columns):return before.households.unchanged(after.households,field)
    before_rows = {row.household.id: row for row in before.households}
    after_rows = {row.household.id: row for row in after.households}
    if set(before_rows) != set(after_rows):
        return False
    return all(
        isclose(
            getattr(before_rows[household_id], field),
            getattr(after_rows[household_id], field),
            rel_tol=1e-12,
            abs_tol=1e-8,
        )
        for household_id in before_rows
    )


def _income_enters_changed_rate_band(result: AnnualResult, baseline: Scenario, policy: Scenario) -> bool:
    baseline_thresholds = tax_thresholds_for(baseline, result.year)
    policy_thresholds = tax_thresholds_for(policy, result.year)
    if tuple(baseline_thresholds) != tuple(policy_thresholds):
        return True
    thresholds = baseline_thresholds
    changed = {
        index for index, (before, after) in enumerate(zip(baseline.rates, policy.rates))
        if before != after
    }
    if not changed:
        return True
    from .vector import Columns
    if isinstance(result.households,Columns):
        f=result.households.fields
        lower=(0,*thresholds)[min(changed)]
        return bool(((f.get("pre_base",f["income"])-f["donation"])>lower).any())
    for row in result.households:
        taxable_base = max(0.0, getattr(row,"pre_base",row.income) - row.donation)
        lower = 0.0
        for index in range(5):
            upper = thresholds[index] if index < 4 else float("inf")
            if index in changed and min(taxable_base, upper) > lower:
                return True
            if index < 4:
                lower = thresholds[index]
    return False


def _diagnose(
    initial_households: tuple[HouseholdAgent, ...],
    initial_accounts: Accounts,
    baseline: Scenario,
    policy: Scenario,
    baseline_results: tuple[AnnualResult, ...],
    intervention_results: tuple[AnnualResult, ...],
    intervention_year: int,
) -> tuple[Diagnostic, ...]:
    diagnostics: list[Diagnostic] = []
    per_year = {b.year: _changed_parameters(baseline, policy, b.year, b, p)
                for b, p in zip(baseline_results, intervention_results, strict=True)}
    if not any(per_year.values()):
        return ()
    donors = sum(household.group == "high" for household in initial_households)
    recipients = sum(household.group == "low" for household in initial_households)
    first_effect_year = intervention_year + 1
    eligible_weight=fsum(h.weight for h in initial_households if h.group=="low")
    for before, after in zip(baseline_results, intervention_results):
        year = after.year
        if year <= intervention_year:
            diagnostics.append(Diagnostic(
                "before_intervention", "info", year, "当前统计年份尚未到政策生效快照。",
                {"year": year, "intervention_year": intervention_year},
            ))
            continue
        changed = per_year[year]
        if not changed:
            continue
        diagnostics.append(Diagnostic("parameter_changed","info",year,
            "当年适用参数有变化，效果须对照同年结果。",{"parameters":list(changed),"resultChanged": before != after}))
        if recipients == 0:
            diagnostics.append(Diagnostic(
                "no_eligible_recipients", "warning", year, "样本中没有低收入家庭，无法发生社保医保或公益到账。",
                {"eligible_recipient_households": 0},
            ))
        if donors == 0:
            diagnostics.append(Diagnostic(
                "no_eligible_donors", "warning", year, "样本中没有高收入家庭，无法发生家庭捐赠。",
                {"eligible_donor_households": 0},
            ))

        opening = initial_accounts if year == 1 else intervention_results[year - 2].accounts
        budget = opening.medical + 0.10 * _sum_field(after, "tax")
        demand = (
            policy.rules.medical_standard * eligible_weight
            if policy.rules.medical_standard is not None else None
        )
        actual_payment = _sum_field(after, "medical")
        if demand is not None and demand > budget and actual_payment < demand - 1e-9:
            diagnostics.append(Diagnostic(
                "medical_budget_shortfall", "warning", year,
                "专项可用资金低于按标准计算的给付需求。",
                {"available": budget, "demand": demand, "shortfall": demand - budget},
            ))
        if (
            "medical_standard" in changed
            and policy.rules.medical_surplus == "redistribute_low"
            and recipients > 0
            and actual_payment > 0
            and isclose(actual_payment, budget, rel_tol=1e-12, abs_tol=1e-8)
            and _field_unchanged(before, after, "medical")
        ):
            diagnostics.append(Diagnostic(
                "medical_standard_neutralized", "warning", year,
                "全额补发使标准调整未改变当年社保医保实际给付。",
                {"baseline_payment": _sum_field(before, "medical"),
                 "intervention_payment": actual_payment},
            ))

        channel_by_parameter = {
            "tax_schedule": ("tax",),
            "tax_threshold_schedule": ("tax",),
            "donation_amount": ("donation",),
            "rates": ("tax",),
            "thresholds": ("tax",),
            "tax_base": ("tax",),
            "deduction": ("tax",),
            "intensity": ("donation",),
            "medical_standard": ("medical",),
            "medical_surplus": ("medical",),
            "charity": ("charity",),
            "spending_fraction": ("consumption",),
            "wealth_basis": ("income",),
        }
        for parameter in changed:
            fields = channel_by_parameter.get(parameter)
            if fields and all(_field_unchanged(before, after, field) for field in fields):
                diagnostics.append(Diagnostic(
                    "parameter_no_effect", "info", year,
                    f"参数 {parameter} 已改变，但对应年度汇总计算结果未变化。",
                    {"parameter": parameter, "year": year},
                ))
        if (
            "rates" in changed
            and baseline.rules.tax_schedule == "five_bracket"
            and policy.rules.tax_schedule == "five_bracket"
            and not _income_enters_changed_rate_band(after, baseline, policy)
        ):
            diagnostics.append(Diagnostic(
                "income_outside_changed_brackets", "info", year,
                "当前应税收入没有进入发生变化的边际税率档。",
                {"households_checked": len(after.households),
                 "changed_rate_bands": sum(a != b for a, b in zip(baseline.rates, policy.rates))},
            ))
    if first_effect_year > baseline.years:
        diagnostics.append(Diagnostic(
            "policy_after_horizon", "info", None, "政策生效年份晚于观测期，观测期内不产生政策效果。",
            {"intervention_year": intervention_year, "years": baseline.years},
        ))
    return tuple(diagnostics)


def analyze_policy(
    initial_households: tuple[HouseholdAgent, ...],
    initial_accounts: Accounts,
    baseline_results: tuple[AnnualResult, ...],
    intervention_results: tuple[AnnualResult, ...],
    baseline: Scenario,
    policy: Scenario,
    *,
    intervention_year: int,
    grouping: GroupingConfig,
    initial_incomes: Mapping[str, float] | None = None,
    histories=None, summary=False,
) -> PolicyAnalysis:
    baseline.rules.check()
    policy.rules.check()
    if baseline.rules.tax_schedule != "five_bracket":
        raise ValueError("baseline requires five_bracket")
    if baseline.years != policy.years or len(baseline_results) != baseline.years:
        raise ValueError("baseline, policy, and result horizons must match")
    if len(intervention_results) != baseline.years:
        raise ValueError("intervention result horizon does not match")
    if type(intervention_year) is not int or not 0 <= intervention_year <= baseline.years:
        raise ValueError("intervention_year must be an integer within the simulation horizon")
    for year, (before, after) in enumerate(zip(baseline_results, intervention_results), start=1):
        if year <= intervention_year and before != after:
            raise ValueError("baseline and intervention paths must match before intervention")

    if histories is None:
        histories=tuple(build_group_history(initial_households,path,grouping,initial_incomes=initial_incomes)
                        for path in (baseline_results,intervention_results))
    baseline_history,intervention_history=histories
    common=intervention_year+1
    if baseline.rules.debt_half_width!=policy.rules.debt_half_width:
        raise ValueError("两情景须共用初始化负债规则")
    base_initial_stats = policy_initial_stats = ()
    if not summary or grouping.mode=="fixed_initial":
        initial_groups = {household.id: household.group for household in initial_households}
        base_by_year = {0: initial_groups}
        policy_by_year = {0: initial_groups}
        for result in baseline_results:
            base_by_year[result.year] = initial_groups
        for result in intervention_results:
            policy_by_year[result.year] = initial_groups
        base_initial_stats = _path_statistics(
            initial_households, baseline_results, baseline.rules.debt_half_width, base_by_year
        )
        policy_initial_stats = _path_statistics(
            initial_households, intervention_results, policy.rules.debt_half_width, policy_by_year, base_initial_stats[:common]
        )
    base_current_stats = base_initial_stats if grouping.mode == "fixed_initial" else _path_statistics(
        initial_households, baseline_results, baseline.rules.debt_half_width,
        {snapshot.year: snapshot.current_by_id for snapshot in baseline_history},
    )
    policy_current_stats = policy_initial_stats if grouping.mode == "fixed_initial" else _path_statistics(
        initial_households, intervention_results, policy.rules.debt_half_width,
        {snapshot.year: snapshot.current_by_id for snapshot in intervention_history}, base_current_stats[:common],
    )

    effects = []
    for year in range(baseline.years + 1):
        effects.append(AnnualPolicyEffect(
            year,
            () if summary else _group_effects(base_initial_stats[year], policy_initial_stats[year]),
            _group_effects(base_current_stats[year], policy_current_stats[year]),
        ))

    base_funding, policy_funding = [], []
    base_opening = policy_opening = initial_accounts
    if baseline_results:
        for base_result, policy_result in zip(baseline_results, intervention_results):
            base_detail = government_and_charity_details(
                base_result, base_opening,
                medical_standard=baseline.rules.medical_standard,
            )
            policy_detail = (
                base_detail
                if policy_result is base_result
                and policy_result.year <= intervention_year
                else government_and_charity_details(
                    policy_result,
                    policy_opening,
                    medical_standard=(
                        baseline.rules.medical_standard
                        if policy_result.year <= intervention_year
                        else policy.rules.medical_standard
                    ),
                )
            )
            base_funding.append(base_detail)
            policy_funding.append(policy_detail)
            base_opening, policy_opening = base_result.accounts, policy_result.accounts
    diagnostics = _diagnose(
        initial_households, initial_accounts, baseline, policy,
        baseline_results, intervention_results,
        intervention_year,
    )
    return PolicyAnalysis(
        tuple(effects), base_current_stats, policy_current_stats, diagnostics,
        tuple(base_funding), tuple(policy_funding),
    )
