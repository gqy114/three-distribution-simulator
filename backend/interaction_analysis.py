"""二次分配与第三次分配的交互效应分析（第三阶段任务 10）。

四组情景：

- S0：维持模型基准规则（保留完整的三次分配机制）；
- S2：只调整二次分配政策，其他参数与基准完全相同；
- S3：只调整第三次分配政策，其他参数与基准完全相同；
- S23：同时调整二次分配与第三次分配政策。

对任意同口径指标 Z：E2 = Z2 − Z0，E3 = Z3 − Z0，E23 = Z23 − Z0，
E_interaction = Z23 − Z2 − Z3 + Z0。占比类差异以百分点（percentage_point）表示；
不可用指标传播不可用，不补 0。

二次分配允许改变的参数集合为 ``SECONDARY_PARAMETERS``（税率、税档阈值/时间表、
社保医保规则）；第三次分配允许改变的参数集合为 ``THIRD_PARAMETERS``（捐赠强度、
逐户基准金额函数、公益款流向规则）。混入其他参数直接拒绝：仅调整某项政策时，
另一项分配机制必须维持基准参数，不得借机关闭。

交互效应只表示指标层面的非加性变化，不自动代表政策优劣，也不得解释为现实世界
因果关系。
"""

from dataclasses import dataclass, replace
from math import fsum, isclose
from typing import Mapping

from reference.model import GROUPS

from .inequality import compute_inequality
from .simulation import (
    AnnualResult,
    _policy_path,
    simulate,
    tax_thresholds_for,
    validate_scenario,
)
from .statistics import Metric

SECONDARY_PARAMETERS = (
    "rates",
    "thresholds",
    "tax_threshold_schedule",
    "medical_standard",
    "medical_scope",
    "medical_surplus",
)
THIRD_PARAMETERS = (
    "intensity",
    "donation_amount",
    "charity",
)
_SCENARIO_FIELDS = ("rates", "tax_threshold_schedule", "intensity", "donation_amount")
_RULES_FIELDS = ("thresholds", "medical_standard", "medical_scope", "medical_surplus", "charity")
_SCENARIO_NAMES = ("S0", "S2", "S3", "S23")


@dataclass(frozen=True)
class InteractionTerm:
    key: str
    value_unit: str
    difference_unit: str
    baseline: Metric
    e_secondary: Metric
    e_third: Metric
    e_joint: Metric
    interaction: Metric


@dataclass(frozen=True)
class InteractionYear:
    year: int
    terms: tuple[InteractionTerm, ...]


@dataclass(frozen=True)
class InteractionReport:
    intervention_year: int
    scenarios: tuple[str, ...]
    years: tuple[InteractionYear, ...]
    secondary_parameters: tuple[str, ...]
    third_parameters: tuple[str, ...]


def _check_baseline(baseline) -> None:
    baseline.rules.check()
    if baseline.rules.tax_schedule != "five_bracket":
        raise ValueError("baseline requires five_bracket")
    if baseline.rules.medical_standard != 1500:
        raise ValueError("baseline medical_standard must be 1500")


def build_policy_scenario(base, changes, *, allowed, label):
    """在基准情景上只应用允许的参数变更，并做完整校验。"""
    changes = dict(changes)
    unknown = sorted(set(changes) - set(allowed))
    if unknown:
        raise ValueError(
            label + "情景不允许改变的参数: " + ", ".join(unknown))
    rules_changes = {key: value for key, value in changes.items() if key in _RULES_FIELDS}
    scenario_changes = {key: value for key, value in changes.items() if key in _SCENARIO_FIELDS}
    leftover = set(changes) - set(rules_changes) - set(scenario_changes)
    if leftover:
        raise ValueError(label + "情景包含未识别参数: " + ", ".join(sorted(leftover)))
    rules = replace(base.rules, **rules_changes) if rules_changes else base.rules
    scenario = replace(base, rules=rules, **scenario_changes)
    validate_scenario(scenario)
    return scenario


def build_interaction_scenarios(baseline, *, secondary_changes=None, third_changes=None):
    """构造 S0/S2/S3/S23 四组情景（S0 即基准情景本身）。"""
    secondary = dict(secondary_changes or {})
    third = dict(third_changes or {})
    _check_baseline(baseline)
    overlap = set(secondary) & set(third)
    if overlap:
        raise ValueError(
            "二次分配与第三次分配情景不得同时修改同一参数: " + ", ".join(sorted(overlap)))
    s2 = build_policy_scenario(
        baseline, secondary, allowed=SECONDARY_PARAMETERS, label="二次分配")
    s3 = build_policy_scenario(
        baseline, third, allowed=THIRD_PARAMETERS, label="第三次分配")
    s23 = build_policy_scenario(
        s2, third, allowed=THIRD_PARAMETERS, label="第三次分配")
    return {"S0": baseline, "S2": s2, "S3": s3, "S23": s23}


def interaction_paths(households, accounts, baseline, *, intervention_year,
                      secondary_changes=None, third_changes=None):
    """运行四组情景，返回 ``{"S0": ..., "S2": ..., "S3": ..., "S23": ...}`` 年度结果。"""
    if type(intervention_year) is not int or not 0 <= intervention_year <= baseline.years:
        raise ValueError("intervention_year must be an integer within 0..years")
    scenarios = build_interaction_scenarios(
        baseline, secondary_changes=secondary_changes, third_changes=third_changes)
    sample = tuple(households)
    base = simulate(sample, accounts, baseline)
    paths = {"S0": base}
    for name in ("S2", "S3", "S23"):
        paths[name] = _policy_path(sample, accounts, baseline, scenarios[name],
                                   intervention_year, base[:intervention_year])
    return paths


def _household_signature(result: AnnualResult):
    return {
        row.household.id: (
            row.household.group,
            row.household.people,
            row.household.weight,
            row.household.labor0,
            row.household.fixed_assets,
            row.household.epsilon,
        )
        for row in result.households
    }


def _same_year(left, right):
    # 逐户核对按稳定编号进行，允许导入路径重排。
    if left is right:
        return True
    by_id = {r.household.id:r for r in left.households}
    return (left.year == right.year and left.accounts == right.accounts
            and left.balance_error == right.balance_error
            and len(by_id) == len(left.households) == len(right.households)
            and by_id == {r.household.id:r for r in right.households}
            and sorted(left.donor_bases) == sorted(right.donor_bases))


def _validate_paths(paths, intervention_year):
    if type(intervention_year) is not int or intervention_year < 0:
        raise ValueError("intervention_year must be a non-negative integer")
    if set(paths) != set(_SCENARIO_NAMES):
        raise ValueError("paths must provide exactly S0, S2, S3 and S23")
    normalized = {name: tuple(paths[name]) for name in _SCENARIO_NAMES}
    lengths = {len(path) for path in normalized.values()}
    if len(lengths) != 1:
        raise ValueError("四组情景必须使用相同期限的年度结果")
    length = lengths.pop()
    if length == 0:
        raise ValueError("四组情景的年度结果不能为空")
    if length < intervention_year:
        raise ValueError("intervention_year exceeds the horizon")
    years = [result.year for result in normalized["S0"]]
    if years != list(range(1, length + 1)):
        raise ValueError("年度结果必须从第 1 年起连续")
    for name in ("S2", "S3", "S23"):
        if [result.year for result in normalized[name]] != years:
            raise ValueError("四组情景的年份必须一致")
    reference = normalized["S0"]
    initial = reference[0]
    if not initial.opening_sample or initial.opening_accounts is None:
        raise ValueError("交互分析缺少可核对的初始家庭样本或期初账户")
    openings = {h.id: h for h in initial.opening_sample}
    for name, path in normalized.items():
        first = path[0]
        if first.opening_accounts != initial.opening_accounts:
            raise ValueError(f"{name} 政府、专项或公益期初账户不一致")
        if len(first.opening_sample) != len(openings) or {h.id:h for h in first.opening_sample} != openings:
            raise ValueError(f"{name} 必须使用相同初始家庭样本，含逐户储蓄、固定资产及负债扰动")
        if len(first.households) != len(openings) or {r.household.id for r in first.households} != openings.keys():
            raise ValueError("初始家庭编号不匹配")
    for index, original in enumerate(reference):
        signature = _household_signature(original)
        for name in ("S2", "S3", "S23"):
            result = normalized[name][index]
            if result is original:
                continue
            if _household_signature(result) != signature:
                raise ValueError(
                    "四组情景必须使用相同初始家庭样本（样本户、分组、权重、人数、基期收入、"
                    "固定资产与扰动一致）")
            if result.year <= intervention_year and not _same_year(result, original):
                raise ValueError("政策生效前四组情景的年度结果必须一致")
    reference_income = {row.household.id: row.income for row in reference[0].households}
    for name in ("S2", "S3", "S23"):
        incomes = {row.household.id: row.income for row in normalized[name][0].households}
        if set(incomes) != set(reference_income) or any(
            not isclose(incomes[key], reference_income[key], rel_tol=1e-12, abs_tol=1e-9)
            for key in incomes
        ):
            raise ValueError(
                "四组情景必须使用相同初始家庭样本与非实验参数（第 1 年收入不一致）")
    return normalized


def snapshot_metrics(result: AnnualResult, effective, group_of) -> dict[str, Metric]:
    rows = result.households
    weights = [row.household.weight for row in rows]
    metrics: dict[str, Metric] = {}
    total_wealth = fsum(weight * row.wealth for weight, row in zip(weights, rows))
    negative_wealth = any(row.wealth < 0 for row in rows)
    metrics["total:net_wealth"] = Metric(total_wealth, "CNY")
    metrics["total:government_tax"] = Metric(
        fsum(weight * row.tax for weight, row in zip(weights, rows)), "CNY/year")
    metrics["total:donation"] = Metric(
        fsum(weight * row.donation for weight, row in zip(weights, rows)), "CNY/year")
    metrics["total:medical_transfer"] = Metric(
        fsum(weight * row.medical for weight, row in zip(weights, rows)), "CNY/year")
    metrics["total:charity_transfer"] = Metric(
        fsum(weight * row.charity for weight, row in zip(weights, rows)), "CNY/year")
    buckets = {g:[] for g in GROUPS}
    for row,weight in zip(rows,weights):
        buckets[group_of[row.household.id]].append((row,weight))
    for group in GROUPS:
        pairs = buckets[group]
        weight_sum = fsum(weight for _, weight in pairs)
        group_wealth = fsum(weight * row.wealth for row, weight in pairs)
        group_income = fsum(weight * row.income for row, weight in pairs)
        metrics[group + ":net_wealth"] = Metric(group_wealth, "CNY")
        if weight_sum <= 0:
            metrics[group + ":mean_income"] = Metric.unavailable(
                "CNY/household/year", "该组没有加权家庭，户均收入不可用")
        else:
            metrics[group + ":mean_income"] = Metric(
                group_income / weight_sum, "CNY/household/year")
        if negative_wealth or total_wealth <= 0:
            metrics[group + ":net_wealth_share"] = Metric.unavailable(
                "ratio", "存在负净财富或净财富总量非正，财富占比不可用")
        else:
            metrics[group + ":net_wealth_share"] = Metric(
                group_wealth / total_wealth, "ratio")
    if effective.rules.tax_schedule == "five_bracket":
        thresholds = tax_thresholds_for(effective, result.year)
        rates = effective.rates
    else:
        thresholds = None
        rates = None
    inequality = compute_inequality(
        result, rates=rates, thresholds=thresholds, group_of=group_of)
    metrics["total:income_gini_pretax"] = inequality.income_gini_pretax
    metrics["total:income_gini_posttax"] = inequality.income_gini_posttax
    metrics["total:wealth_gini"] = inequality.wealth_gini
    metrics["total:middle_household_share"] = inequality.middle_household_share
    metrics["total:middle_population_share"] = inequality.middle_population_share
    metrics["total:high_low_mean_income_ratio"] = inequality.high_low_mean_income_ratio
    return metrics


def _difference(first: Metric, second: Metric, *, share: bool, unit: str) -> Metric:
    out_unit = "percentage_point" if share else unit
    if not first.available or not second.available:
        reasons = []
        for metric in (first, second):
            if not metric.available and metric.reason and metric.reason not in reasons:
                reasons.append(metric.reason)
        return Metric.unavailable(out_unit, "；".join(reasons) or "指标不可用")
    scale = 100.0 if share else 1.0
    return Metric((first.value - second.value) * scale, out_unit)


def _interaction(z23: Metric, z2: Metric, z3: Metric, z0: Metric, *,
                 share: bool, unit: str) -> Metric:
    out_unit = "percentage_point" if share else unit
    values = (z23, z2, z3, z0)
    if any(not metric.available for metric in values):
        reasons = []
        for metric in values:
            if not metric.available and metric.reason and metric.reason not in reasons:
                reasons.append(metric.reason)
        return Metric.unavailable(out_unit, "；".join(reasons) or "指标不可用")
    scale = 100.0 if share else 1.0
    return Metric(
        (z23.value - z2.value - z3.value + z0.value) * scale, out_unit)


def interaction_from_paths(paths, *, baseline, policies, intervention_year,
                           group_of: Mapping[str, str] | None = None) -> InteractionReport:
    """由四组年度结果计算交互效应；校验样本、期限与干预前一致性。"""
    normalized = _validate_paths(paths, intervention_year)
    return _report(normalized, baseline, policies, intervention_year, group_of, replay=True)


def _report(normalized, baseline, policies, intervention_year, group_of, *, replay):
    _check_baseline(baseline)
    if set(policies) != set(_SCENARIO_NAMES):
        raise ValueError("policies must provide exactly S0, S2, S3 and S23")
    policy_map = {name: policies[name] for name in _SCENARIO_NAMES}
    if policies["S0"] != baseline or len(normalized["S0"]) != baseline.years:
        raise ValueError("基准规则或期限不一致")
    def factors(name, keys):
        cfg = policies[name]
        return {k: getattr(cfg.rules if k in _RULES_FIELDS else cfg, k) for k in keys}
    expected = build_interaction_scenarios(
        baseline, secondary_changes=factors("S2", SECONDARY_PARAMETERS),
        third_changes=factors("S3", THIRD_PARAMETERS))
    if expected != policy_map:
        raise ValueError("四情景仅允许指定二次、第三次因素独立变化，联合方案须与两单项一致")
    first_rows = normalized["S0"][0].households
    if group_of is None:
        group_of = {row.household.id: row.household.group for row in first_rows}
    elif set(group_of) != {row.household.id for row in first_rows}:
        raise ValueError("group_of must provide exactly one group per household id")
    metrics_by_scenario: dict[str, list[dict[str, Metric]]] = {}
    for name in _SCENARIO_NAMES:
        per_year = []
        for result in normalized[name]:
            config = baseline if result.year <= intervention_year else policy_map[name]
            if result.applied_rules != (
                config.rules, tuple(config.rates), config.intensity, tuple(tax_thresholds_for(config,result.year))
            ):
                raise ValueError(f"{name} 第{result.year}年实际使用的规则与实验设计不一致")
            if name != "S0" and result is normalized["S0"][result.year-1]:
                per_year.append(metrics_by_scenario["S0"][result.year-1])
                continue
            if name == "S0" or result.year <= intervention_year:
                effective = baseline
            else:
                effective = policy_map[name]
            per_year.append(snapshot_metrics(result, effective, group_of))
        if replay:
            first = normalized[name][0]
            regenerated = _policy_path(first.opening_sample, first.opening_accounts,
                                        baseline, policy_map[name], intervention_year)
            for actual, expected_year in zip(normalized[name], regenerated, strict=True):
                if not _same_year(actual, expected_year):
                    raise ValueError(f"{name} 第{actual.year}年逐户结果或账户与期初重放不一致")
        metrics_by_scenario[name] = per_year
    years = []
    for index, result in enumerate(normalized["S0"]):
        keys = sorted(metrics_by_scenario["S0"][index])
        terms = []
        for key in keys:
            z0 = metrics_by_scenario["S0"][index][key]
            z2 = metrics_by_scenario["S2"][index][key]
            z3 = metrics_by_scenario["S3"][index][key]
            z23 = metrics_by_scenario["S23"][index][key]
            share = key.endswith("_share")
            difference_unit = "percentage_point" if share else z0.unit
            terms.append(InteractionTerm(
                key=key,
                value_unit=z0.unit,
                difference_unit=difference_unit,
                baseline=z0,
                e_secondary=_difference(z2, z0, share=share, unit=z0.unit),
                e_third=_difference(z3, z0, share=share, unit=z0.unit),
                e_joint=_difference(z23, z0, share=share, unit=z0.unit),
                interaction=_interaction(z23, z2, z3, z0, share=share, unit=z0.unit),
            ))
        years.append(InteractionYear(result.year, tuple(terms)))
    return InteractionReport(
        intervention_year=intervention_year,
        scenarios=_SCENARIO_NAMES,
        years=tuple(years),
        secondary_parameters=(),
        third_parameters=(),
    )


def analyze_interaction(households, accounts, baseline, *, intervention_year,
                        secondary_changes=None, third_changes=None,
                        group_of: Mapping[str, str] | None = None) -> InteractionReport:
    """一次性构造四组情景并计算交互效应。"""
    scenarios = build_interaction_scenarios(
        baseline, secondary_changes=secondary_changes, third_changes=third_changes)
    paths = interaction_paths(households, accounts, baseline, intervention_year=intervention_year,
                              secondary_changes=secondary_changes, third_changes=third_changes)
    # 刚生成的四条路径未离开本调用，已逐年对账。外部输入统一经公开入口重放。
    report = _report(_validate_paths(paths, intervention_year), baseline, scenarios,
                     intervention_year, group_of, replay=False)
    return replace(
        report,
        secondary_parameters=tuple(sorted(dict(secondary_changes or {}))),
        third_parameters=tuple(sorted(dict(third_changes or {}))),
    )
