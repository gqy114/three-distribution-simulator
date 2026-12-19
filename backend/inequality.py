"""收入与财富不平等指标（第三阶段任务 9）。

全部指标为**教学辅助分析**，不替代三张核心图。约定：

- 家庭权重 ``household.weight`` 为代表性户数；人口按 ``people × weight`` 汇总；
- 收入为家庭年度初次分配收入（劳动 + 固定资产收益，元/户/年）；
  **税前收入** 指初次分配收入，**税后收入** 指“初次分配收入 − 实缴税 − 捐赠
  + 社保到账 + 公益到账”的可支配资源流量（元/户/年），不含消费；
- 财富为净财富（储蓄 + 固定资产 − 负债，元/户）；
- 基尼系数采用排序 + 加权累计的 O(n log n) 算法，不做截断、平移或强制归一化；
- 存在负财富、加权总量非正、零收入分母等情况返回明确不可用的 ``Metric``
  （``available=False`` + 原因），绝不补 0；
- 组级指标的分组默认取家庭初始分组，可由调用方传入 ``group_of`` 使用统计分组
  （统计分组不改变政策资格）。

组有效税率分母明确为**该组当年初次分配收入总额**（元/年）；实际捐赠成本 =
捐赠金额 − 完整五段超额累进函数下的实际节税额；缺少当年税档/税率时该项不可用。
"""

from dataclasses import dataclass
from math import fsum, isfinite
from typing import Mapping

from reference.model import GROUPS, tax as reference_tax

from .statistics import Metric


def weighted_gini(values, weights, *, unit: str = "ratio") -> Metric:
    """加权基尼系数（排序 + 加权累计，不截断、不平移、不归一化）。

    对非负取值按 ``G = Σ w_i (2·midcum_i − W) x_i / (W · Σ w_i x_i)`` 计算，
    结果与把权重展开成重复样本的标准基尼系数一致。
    """
    values = tuple(values)
    weights = tuple(weights)
    if len(values) != len(weights):
        raise ValueError("values and weights must have the same length")
    if not values:
        raise ValueError("at least one household is required")
    return _gini(values, weights, _weight_total(weights), unit)


def _weight_total(weights):
    for weight in weights:
        if isinstance(weight, bool) or not isinstance(weight, (int, float)):
            raise ValueError("weights must be finite positive numbers")
        if not isfinite(weight) or weight <= 0:
            raise ValueError("weights must be finite positive numbers")
    return fsum(weights)


def _gini(values, weights, total_weight, unit="ratio"):
    negative = False
    for value in values:
        if (
            type(value) is not float
            and (isinstance(value, bool) or not isinstance(value, (int, float)))
        ) or not isfinite(value):
            raise ValueError("values must be finite numbers")
        if value < 0:
            negative = True
    if negative:
        return Metric.unavailable(unit, "存在负值，暂未确定负值分布的基尼处理方法，不提供基尼系数")
    # 单位户权重可直接排序值，累加顺序和加权公式完全相同。
    unweighted = weights.count(1.0) == len(weights)
    total_value = (
        fsum(values)
        if unweighted
        else fsum(weight * value for weight, value in zip(weights, values))
    )
    if total_value <= 0:
        return Metric.unavailable(unit, "加权总量非正，基尼系数不可用")
    if unweighted:
        weighted_sum = 0.0
        coefficient = 1.0 - total_weight
        for value in sorted(values):
            weighted_sum += coefficient * value
            coefficient += 2.0
        return Metric(weighted_sum / (total_weight * total_value), unit)
    order = sorted(range(len(values)), key=values.__getitem__)
    weighted_sum = 0.0
    cumulative = 0.0
    for index in order:
        value = values[index]
        weight = weights[index]
        midpoint = cumulative + weight / 2.0
        weighted_sum += weight * (2.0 * midpoint - total_weight) * value
        cumulative += weight
    return Metric(weighted_sum / (total_weight * total_value), unit)


def tax_saving(income: float, donation: float, rates, thresholds) -> float:
    """完整五段函数下的实际节税额：T(income) − T([income − donation]_+)。"""
    return (reference_tax(income, rates, thresholds)
            - reference_tax(max(0.0, income - donation), rates, thresholds))


@dataclass(frozen=True)
class GroupInequality:
    group: str
    income_share: Metric
    wealth_share: Metric
    effective_tax_rate: Metric
    donation_cost: Metric


@dataclass(frozen=True)
class CoreInequality:
    income_gini_pretax: Metric
    income_gini_posttax: Metric
    wealth_gini: Metric
    effective_tax_rate_by_group: tuple[Metric, ...]


@dataclass(frozen=True)
class InequalitySnapshot:
    year: int
    income_gini_pretax: Metric
    income_gini_posttax: Metric
    wealth_gini: Metric
    income_share_by_group: tuple[Metric, ...]
    wealth_share_by_group: tuple[Metric, ...]
    middle_household_share: Metric
    middle_population_share: Metric
    high_low_mean_income_ratio: Metric
    effective_tax_rate_by_group: tuple[Metric, ...]
    donation_cost_by_group: tuple[Metric, ...]
    groups: tuple[GroupInequality, ...]
    wealth_basis: str = "net_wealth"


def _ratio(numerator: float, denominator: float, unit: str, reason: str) -> Metric:
    if denominator <= 0:
        return Metric.unavailable(unit, reason)
    return Metric(numerator / denominator, unit)


def compute_inequality(
    result,
    *,
    rates=None,
    thresholds=None,
    group_of: Mapping[str, str] | None = None,
    core_only=False,
) -> InequalitySnapshot | CoreInequality:
    """对某个年末快照（``AnnualResult``）计算全部不平等指标。"""
    rows = tuple(result.households)
    if not rows:
        raise ValueError("at least one household is required")
    if group_of is None:
        group_of = {row.household.id: row.household.group for row in rows}
    if set(group_of) != {row.household.id for row in rows}:
        raise ValueError("group_of must provide exactly one group per household id")
    for group in group_of.values():
        if group not in GROUPS:
            raise ValueError("unknown group in group_of: " + str(group))

    weights = tuple(row.household.weight for row in rows)
    pretax = tuple(row.income for row in rows)
    wealth = tuple(row.wealth for row in rows)
    posttax = tuple(
        row.income - row.tax - row.donation + row.medical + row.charity
        for row in rows
    )

    weight_total = _weight_total(weights)
    income_gini_pretax = _gini(pretax, weights, weight_total)
    income_gini_posttax = _gini(posttax, weights, weight_total)
    wealth_gini = _gini(wealth, weights, weight_total)

    if core_only:
        # 与完整模式相同的累加顺序，省去成本与高级分组统计。
        incomes = dict.fromkeys(GROUPS, 0.0)
        taxes = dict.fromkeys(GROUPS, 0.0)
        for row, weight in zip(rows, weights):
            key = group_of[row.household.id]
            incomes[key] += weight * row.income
            taxes[key] += weight * row.tax
        rates_by_group = tuple(_ratio(taxes[g], incomes[g], "ratio",
            "该组初次分配收入非正，有效税率不可用") for g in GROUPS)
        return CoreInequality(income_gini_pretax, income_gini_posttax, wealth_gini, rates_by_group)

    negative_wealth = any(value < 0 for value in wealth)
    wealth_reason = (
        "存在负净财富，暂未确定其占比处理方式"
        if negative_wealth else "净财富总量非正，占比不可用"
    )
    income_reason = "初次分配收入总量非正，占比与有效税率不可用"
    wealth_total = fsum(w * v for w, v in zip(weights, wealth))
    income_total = fsum(w * v for w, v in zip(weights, pretax))

    group_income = {group: 0.0 for group in GROUPS}
    group_wealth = {group: 0.0 for group in GROUPS}
    group_tax = {group: 0.0 for group in GROUPS}
    group_donation = {group: 0.0 for group in GROUPS}
    group_cost = {group: 0.0 for group in GROUPS}
    group_households = {group: 0.0 for group in GROUPS}
    group_population = {group: 0.0 for group in GROUPS}
    tax_basis_available = rates is not None and thresholds is not None
    if tax_basis_available:
        reference_tax(0, rates, thresholds)
        from .simulation import _annual_tax
        tax_due = _annual_tax(thresholds, rates)
    for row, weight in zip(rows, weights):
        group = group_of[row.household.id]
        group_income[group] += weight * row.income
        group_wealth[group] += weight * row.wealth
        group_tax[group] += weight * row.tax
        group_donation[group] += weight * row.donation
        if tax_basis_available and row.donation:
            saving = row.tax_saving if hasattr(row,"tax_saving") else tax_due(row.income) - tax_due(max(0, row.income-row.donation))
            group_cost[group] += weight * (row.donation - saving)
        group_households[group] += weight
        group_population[group] += weight * row.household.people

    total_households = fsum(group_households.values())
    total_population = fsum(group_population.values())

    income_shares = []
    wealth_shares = []
    effective_rates = []
    donation_costs = []
    group_snapshots = []
    for group in GROUPS:
        income_share = (
            Metric.unavailable("ratio", income_reason)
            if income_total <= 0
            else Metric(group_income[group] / income_total, "ratio")
        )
        if negative_wealth or wealth_total <= 0:
            wealth_share = Metric.unavailable("ratio", wealth_reason)
        else:
            wealth_share = Metric(group_wealth[group] / wealth_total, "ratio")
        if group_income[group] <= 0:
            effective_rate = Metric.unavailable(
                "ratio", "该组初次分配收入非正，有效税率不可用")
        else:
            effective_rate = Metric(group_tax[group] / group_income[group], "ratio")
        if not tax_basis_available:
            cost = Metric.unavailable("CNY/year", "缺少当年税档门槛与税率，无法计算实际节税")
        else:
            cost = Metric(group_cost[group], "CNY/year")
        income_shares.append(income_share)
        wealth_shares.append(wealth_share)
        effective_rates.append(effective_rate)
        donation_costs.append(cost)
        group_snapshots.append(GroupInequality(
            group, income_share, wealth_share, effective_rate, cost))

    middle_households = group_households["mid"]
    middle_population = group_population["mid"]
    middle_household_share = (
        Metric.unavailable("ratio", "加权家庭户数总量非正")
        if total_households <= 0 else Metric(middle_households / total_households, "ratio")
    )
    middle_population_share = (
        Metric.unavailable("ratio", "加权人口总量非正")
        if total_population <= 0 else Metric(middle_population / total_population, "ratio")
    )

    low_weight = group_households["low"]
    high_weight = group_households["high"]
    low_mean = group_income["low"] / low_weight if low_weight > 0 else None
    high_mean = group_income["high"] / high_weight if high_weight > 0 else None
    if low_mean is None or high_mean is None or low_mean <= 0:
        high_low_ratio = Metric.unavailable(
            "ratio", "低收入组或高收入组无有效户数/低收入组户均收入非正，比值不可用")
    else:
        high_low_ratio = Metric(high_mean / low_mean, "ratio")

    return InequalitySnapshot(
        year=result.year,
        income_gini_pretax=income_gini_pretax,
        income_gini_posttax=income_gini_posttax,
        wealth_gini=wealth_gini,
        income_share_by_group=tuple(income_shares),
        wealth_share_by_group=tuple(wealth_shares),
        middle_household_share=middle_household_share,
        middle_population_share=middle_population_share,
        high_low_mean_income_ratio=high_low_ratio,
        effective_tax_rate_by_group=tuple(effective_rates),
        donation_cost_by_group=tuple(donation_costs),
        groups=tuple(group_snapshots),
    )
