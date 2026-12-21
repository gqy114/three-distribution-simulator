"""Weighted snapshot statistics without changing simulation state or rules."""

from operator import itemgetter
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


# 按原始顺序保存加权数值。全体和各组分别精确求和，不对组和二次舍入。
_COLUMNS = {
    name: i
    for i, name in enumerate(
        (
            "weight",
            "population",
            "savings",
            "fixed_assets",
            "debt",
            "net_wealth",
            "income",
            "consumption",
            "tax",
            "donation",
            "medical",
            "charity",
        )
    )
}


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
):
    if type(year) is not int or not 0 <= year <= 50:
        raise ValueError("year must be an integer from 0 to 50")
    households = tuple(row.household if isinstance(row, HouseholdYear) else row for row in rows)
    ids = [household.id for household in households]
    if len(set(ids)) != len(ids):
        raise ValueError("duplicate household id in snapshot")
    if group_assignments is not None and set(group_assignments) != set(ids):
        raise ValueError("group assignments must match snapshot household ids")

    # 行式输入允许仅含存量的快照。缺少任一年度流量时，整帧不发布流量指标。
    missing = False
    out = []
    buckets = {group: [] for group in GROUPS}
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
        w = household.weight
        if not (w > 0 and isfinite(w) and isfinite(savings) and isfinite(fixed_assets)
                and isfinite(debt) and isfinite(wealth)):
            raise ValueError(f"invalid snapshot values for household {household.id!r}")
        flows = (income, consumption, tax, donation, medical, charity)
        if any(v is not None and not isfinite(v) for v in flows):
            raise ValueError(f"non-finite annual flow for household {household.id!r}")
        if None in flows:
            missing = True
            income = consumption = tax = donation = medical = charity = 0.0
        values = (
            w,
            w * household.people,
            savings * w,
            fixed_assets * w,
            debt * w,
            wealth * w,
            income * w,
            consumption * w,
            tax * w,
            donation * w,
            medical * w,
            charity * w,
        )
        out.append(values)
        buckets[group].append(values)
    return out, buckets, missing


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
    from .vector import Columns
    missing = False
    if isinstance(rows,Columns):
        observations,buckets,values=rows.observations()
        def weighted_sum(items,field,unit):
            return _sum_metric(values[field][items].tolist(),unit)
    else:
        observations,buckets,missing=_observations(year,tuple(rows),debt_half_width,group_assignments)
        def weighted_sum(items,field,unit):
            return _sum_metric(map(itemgetter(_COLUMNS[field]),items),unit)
    count=len(observations)

    def flow_metric(items, field: str, unit: str) -> Metric:
        if year == 0:
            return Metric.unavailable(unit, "第0年为初始快照，年度流量尚未发生")
        if missing:
            return Metric.unavailable(unit, "该快照缺少完整家庭年度流量数据")
        return weighted_sum(items, field, unit)

    weighted_households = weighted_sum(observations, "weight", "household")
    population = weighted_sum(observations, "population", "person")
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
        items = buckets[group]
        group_households = weighted_sum(items, "weight", "household")
        group_population = weighted_sum(items, "population", "person")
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
            else Metric.unavailable("ratio", "收入总量不可用")
        )
        group_wealth_share = _ratio(group_wealth.value, wealth.value, "ratio", "净财富占比")
        group_mean_income = (
            _ratio(group_income.value, group_households.value, "CNY/household/year", "户均收入")
            if group_income.available
            else Metric.unavailable("CNY/household/year", group_income.reason)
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
    income_shares_reason = None if income_shares_meaningful else (
        "第0年为初始快照，年度收入尚未发生" if year == 0 else
        "该快照缺少完整家庭年度流量数据" if missing else
        "总收入非正" if income.value <= 0 else
        "存在负收入组，不能解释为收入构成占比"
    )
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
        "总净财富非正（为零）" if wealth.value == 0 else "总净财富非正（为负）" if wealth.value < 0 else "存在负净财富组，不能绘制为正值构成图"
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
