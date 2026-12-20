"""Weighted snapshot statistics without changing simulation state or rules."""

from dataclasses import dataclass, replace
from math import fsum, isclose, isfinite
from typing import Mapping

from reference.model import GROUPS

from .formulas import initial_debt
from .simulation import AnnualResult, HouseholdAgent, HouseholdYear


@dataclass(frozen=True)
class Metric:
    value: int | float | None
    unit: str
    available: bool = True
    reason: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.unit, str) or not self.unit:
            raise ValueError("metric unit must be explicitly provided")
        if self.available:
            if isinstance(self.value, bool) or not isinstance(self.value, (int, float)):
                raise ValueError("available metrics require a numeric value")
            try:
                finite = isfinite(self.value)
            except OverflowError:
                finite = False
            if not finite:
                raise ValueError("available metrics must be finite")
        elif self.value is not None or not self.reason:
            raise ValueError("unavailable metrics require null value and a reason")

    @classmethod
    def unavailable(cls, unit: str, reason: str) -> "Metric":
        return cls(None, unit, False, reason)


@dataclass(frozen=True)
class GroupStatistics:
    group: str
    sample_households: int
    weighted_households: Metric
    household_share: Metric
    population: Metric
    population_share: Metric
    income_total: Metric
    income_share: Metric
    savings_total: Metric
    fixed_assets_total: Metric
    total_assets: Metric
    debt_total: Metric
    net_wealth_total: Metric
    net_wealth_share: Metric
    mean_income: Metric
    mean_net_wealth: Metric
    tax_total: Metric
    donation_total: Metric
    medical_transfer_total: Metric
    charity_transfer_total: Metric


@dataclass(frozen=True)
class AnnualStatistics:
    year: int
    sample_households: int
    weighted_households: Metric
    population: Metric
    income_total: Metric
    savings_total: Metric
    fixed_assets_total: Metric
    total_assets: Metric
    debt_total: Metric
    net_wealth_total: Metric
    consumption_total: Metric
    tax_total: Metric
    donation_total: Metric
    medical_transfer_total: Metric
    charity_transfer_total: Metric
    income_shares_meaningful: bool
    income_shares_reason: str | None
    wealth_shares_visualizable: bool
    wealth_shares_reason: str | None
    groups: tuple[GroupStatistics, ...]


@dataclass(frozen=True)
class _Observation:
    household: HouseholdAgent
    group: str
    savings: float
    fixed_assets: float
    debt: float
    net_wealth: float
    income: float | None
    consumption: float | None
    tax: float | None
    donation: float | None
    medical: float | None
    charity: float | None


def _sum_metric(values: list[float], unit: str) -> Metric:
    try:
        value = fsum(values)
    except OverflowError as error:
        raise ValueError(f"aggregate exceeds finite range for {unit}") from error
    if not isfinite(value):
        raise ValueError(f"non-finite aggregate for {unit}")
    return Metric(value, unit)


def _ratio(numerator: float, denominator: float, unit: str, label: str) -> Metric:
    if not isfinite(denominator) or denominator == 0:
        return Metric.unavailable(unit, f"{label}: 分母为零")
    if denominator < 0:
        return Metric.unavailable(unit, f"{label}: 分母为负")
    value = numerator / denominator
    if not isfinite(value):
        raise ValueError(f"non-finite ratio for {label}")
    return Metric(value, unit)


def _observations(
    year: int,
    rows: tuple[HouseholdAgent | HouseholdYear, ...],
    debt_half_width: float,
    group_assignments: Mapping[str, str] | None,
) -> tuple[_Observation, ...]:
    if type(year) is not int or not 0 <= year <= 50:
        raise ValueError("year must be an integer from 0 to 50")
    households = tuple(row.household if isinstance(row, HouseholdYear) else row for row in rows)
    ids = [household.id for household in households]
    if len(set(ids)) != len(ids):
        raise ValueError("duplicate household id in snapshot")
    if group_assignments is not None and set(group_assignments) != set(ids):
        raise ValueError("group assignments must match snapshot household ids")

    out = []
    for row in rows:
        household = row.household if isinstance(row, HouseholdYear) else row
        group = group_assignments[household.id] if group_assignments is not None else household.group
        if group not in GROUPS:
            raise ValueError(f"invalid statistical group for household {household.id!r}")
        if isinstance(row, HouseholdYear):
            savings = row.household.savings
            fixed_assets = row.household.fixed_assets
            wealth = row.wealth
            income, consumption = row.income, row.consumption
            tax, donation = row.tax, row.donation
            medical, charity = row.medical, row.charity
        else:
            savings, fixed_assets = row.savings, row.fixed_assets
            debt = initial_debt(
                row.group, fixed_assets, epsilon=row.epsilon, half_width=debt_half_width
            )
            wealth = savings + fixed_assets - debt
            income = consumption = tax = donation = medical = charity = None
        assets = savings + fixed_assets
        debt = assets - wealth
        values = (household.weight, savings, fixed_assets, debt, wealth)
        if any(not isfinite(value) for value in values) or household.weight <= 0:
            raise ValueError(f"invalid snapshot values for household {household.id!r}")
        flow_values = (income, consumption, tax, donation, medical, charity)
        if any(value is not None and not isfinite(value) for value in flow_values):
            raise ValueError(f"non-finite annual flow for household {household.id!r}")
        out.append(_Observation(
            household, group, savings, fixed_assets, debt, wealth, income, consumption,
            tax, donation, medical, charity,
        ))
    return tuple(out)


def aggregate_snapshot(
    year: int,
    rows: tuple[HouseholdAgent | HouseholdYear, ...] | list[HouseholdAgent | HouseholdYear],
    *,
    debt_half_width: float,
    group_assignments: Mapping[str, str] | None = None,
) -> AnnualStatistics:
    """Aggregate one initial or year-end snapshot; year-zero flows stay unavailable."""
    if not isfinite(debt_half_width) or not 0 <= debt_half_width < 0.30:
        raise ValueError("debt_half_width must be explicitly configured in [0, 0.30)")
    observations = _observations(year, tuple(rows), debt_half_width, group_assignments)
    count = len(observations)
    missing_annual_flows = any(
        getattr(item, field) is None
        for item in observations
        for field in ("income", "consumption", "tax", "donation", "medical", "charity")
    )
    if year == 0:
        flow_unavailable_reason = "第0年为初始快照，年度流量尚未发生"
    elif missing_annual_flows:
        flow_unavailable_reason = "该快照缺少完整家庭年度流量数据"
    else:
        flow_unavailable_reason = None

    def weighted_sum(items: tuple[_Observation, ...], field: str, unit: str) -> Metric:
        return _sum_metric(
            [getattr(item, field) * item.household.weight for item in items
             if getattr(item, field) is not None],
            unit,
        )

    def flow_metric(items: tuple[_Observation, ...], field: str, unit: str) -> Metric:
        if flow_unavailable_reason is not None:
            return Metric.unavailable(unit, flow_unavailable_reason)
        return weighted_sum(items, field, unit)

    weighted_households = _sum_metric(
        [item.household.weight for item in observations], "household"
    )
    population = _sum_metric(
        [item.household.weight * item.household.people for item in observations], "person"
    )
    savings = weighted_sum(observations, "savings", "CNY")
    fixed_assets = weighted_sum(observations, "fixed_assets", "CNY")
    assets = _sum_metric([savings.value, fixed_assets.value], "CNY")
    debt = weighted_sum(observations, "debt", "CNY")
    wealth = weighted_sum(observations, "net_wealth", "CNY")
    income = flow_metric(observations, "income", "CNY/year")
    consumption = flow_metric(observations, "consumption", "CNY/year")
    tax = flow_metric(observations, "tax", "CNY/year")
    donation = flow_metric(observations, "donation", "CNY/year")
    medical = flow_metric(observations, "medical", "CNY/year")
    charity = flow_metric(observations, "charity", "CNY/year")

    groups = []
    for group in GROUPS:
        items = tuple(item for item in observations if item.group == group)
        group_households = _sum_metric(
            [item.household.weight for item in items], "household"
        )
        group_population = _sum_metric(
            [item.household.weight * item.household.people for item in items], "person"
        )
        group_wealth = weighted_sum(items, "net_wealth", "CNY")
        group_savings = weighted_sum(items, "savings", "CNY")
        group_fixed_assets = weighted_sum(items, "fixed_assets", "CNY")
        group_assets = _sum_metric(
            [group_savings.value, group_fixed_assets.value], "CNY"
        )
        group_debt = weighted_sum(items, "debt", "CNY")
        group_income = flow_metric(items, "income", "CNY/year")
        group_income_share = (
            _ratio(group_income.value, income.value, "ratio", "收入占比")
            if group_income.available and income.available
            else Metric.unavailable(
                "ratio", group_income.reason or income.reason or "收入总量不可用"
            )
        )
        group_wealth_share = _ratio(group_wealth.value, wealth.value, "ratio", "净财富占比")
        group_mean_income = (
            _ratio(group_income.value, group_households.value, "CNY/household/year", "户均收入")
            if group_income.available
            else Metric.unavailable(
                "CNY/household/year", group_income.reason or "收入总量不可用"
            )
        )
        group_mean_wealth = _ratio(
            group_wealth.value, group_households.value, "CNY/household", "户均净财富"
        )
        groups.append(GroupStatistics(
            group=group,
            sample_households=len(items),
            weighted_households=group_households,
            household_share=_ratio(
                group_households.value, weighted_households.value, "ratio", "家庭占比"
            ),
            population=group_population,
            population_share=_ratio(
                group_population.value, population.value, "ratio", "人口占比"
            ),
            income_total=group_income,
            income_share=group_income_share,
            savings_total=group_savings,
            fixed_assets_total=group_fixed_assets,
            total_assets=group_assets,
            debt_total=group_debt,
            net_wealth_total=group_wealth,
            net_wealth_share=group_wealth_share,
            mean_income=group_mean_income,
            mean_net_wealth=group_mean_wealth,
            tax_total=flow_metric(items, "tax", "CNY/year"),
            donation_total=flow_metric(items, "donation", "CNY/year"),
            medical_transfer_total=flow_metric(items, "medical", "CNY/year"),
            charity_transfer_total=flow_metric(items, "charity", "CNY/year"),
        ))

    grouped_households = fsum(group.weighted_households.value for group in groups)
    grouped_population = fsum(group.population.value for group in groups)
    grouped_wealth = fsum(group.net_wealth_total.value for group in groups)
    if not isclose(grouped_households, weighted_households.value, rel_tol=1e-12, abs_tol=1e-9):
        raise ArithmeticError("group household totals do not reconcile")
    if not isclose(grouped_population, population.value, rel_tol=1e-12, abs_tol=1e-9):
        raise ArithmeticError("group population totals do not reconcile")
    if not isclose(grouped_wealth, wealth.value, rel_tol=1e-12, abs_tol=1e-6):
        raise ArithmeticError("group wealth totals do not reconcile")

    nonnegative_wealth = all(group.net_wealth_total.value >= 0 for group in groups)
    nonnegative_income = income.available and all(
        group.income_total.available and group.income_total.value >= 0
        for group in groups
    )
    income_shares_meaningful = (
        income.available and income.value > 0 and nonnegative_income
    )
    if income_shares_meaningful:
        income_shares_reason = None
    elif not income.available:
        income_shares_reason = income.reason
    elif income.value <= 0:
        income_shares_reason = "总收入非正"
    else:
        income_shares_reason = "存在负收入组，不能解释为收入构成占比"
    if not income_shares_meaningful:
        groups = [
            replace(
                group,
                income_share=Metric.unavailable("ratio", income_shares_reason),
            )
            for group in groups
        ]
    visualizable = wealth.value > 0 and nonnegative_wealth
    reason = None if visualizable else (
        "总净财富非正" if wealth.value <= 0 else "存在负净财富组，不能绘制为正值构成图"
    )
    if not visualizable:
        groups = [
            replace(
                group,
                net_wealth_share=Metric.unavailable("ratio", reason),
            )
            for group in groups
        ]
    else:
        share_total = fsum(group.net_wealth_share.value for group in groups)
        if not isclose(share_total, 1.0, rel_tol=1e-12, abs_tol=1e-12):
            raise ArithmeticError("net wealth shares do not reconcile; refusing normalization")
    if weighted_households.value > 0 and not isclose(
        fsum(group.household_share.value for group in groups), 1.0,
        rel_tol=1e-12, abs_tol=1e-12,
    ):
        raise ArithmeticError("household shares do not reconcile; refusing normalization")
    if population.value > 0 and not isclose(
        fsum(group.population_share.value for group in groups), 1.0,
        rel_tol=1e-12, abs_tol=1e-12,
    ):
        raise ArithmeticError("population shares do not reconcile; refusing normalization")
    if income_shares_meaningful and not isclose(
        fsum(group.income_share.value for group in groups), 1.0,
        rel_tol=1e-12, abs_tol=1e-12,
    ):
        raise ArithmeticError("income shares do not reconcile; refusing normalization")
    return AnnualStatistics(
        year, count, weighted_households, population, income, savings, fixed_assets,
        assets, debt, wealth, consumption, tax, donation, medical, charity,
        income_shares_meaningful, income_shares_reason, visualizable, reason, tuple(groups),
    )


def aggregate_result(
    result: AnnualResult,
    *,
    debt_half_width: float,
    group_assignments: Mapping[str, str] | None = None,
) -> AnnualStatistics:
    return aggregate_snapshot(
        result.year, result.households, debt_half_width=debt_half_width,
        group_assignments=group_assignments,
    )


def statistics_timeline(
    initial_households: tuple[HouseholdAgent, ...],
    results: tuple[AnnualResult, ...],
    *,
    debt_half_width: float,
    group_history: tuple[object, ...] | None = None,
) -> tuple[AnnualStatistics, ...]:
    """Return year 0 plus annual snapshots; optional group history is keyed by year."""
    if tuple(result.year for result in results) != tuple(range(1, len(results) + 1)):
        raise ValueError("annual results must be consecutive and start at year 1")
    if group_history is not None and len(group_history) != len(results) + 1:
        raise ValueError("group history must include year 0 and each annual snapshot")
    if group_history is not None and any(
        getattr(snapshot, "year", None) != year
        for year, snapshot in enumerate(group_history)
    ):
        raise ValueError("group history snapshots must be ordered from year 0")
    initial_groups = getattr(group_history[0], "current_by_id", None) if group_history else None
    output = [aggregate_snapshot(
        0, initial_households, debt_half_width=debt_half_width,
        group_assignments=initial_groups,
    )]
    for index, result in enumerate(results, start=1):
        assignments = getattr(group_history[index], "current_by_id", None) if group_history else None
        output.append(aggregate_result(
            result, debt_half_width=debt_half_width, group_assignments=assignments
        ))
    return tuple(output)
