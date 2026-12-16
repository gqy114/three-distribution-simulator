"""政策实施时间对比实验（第三阶段任务 13）。

固定其他政策条件，只改变政策实施年份（``intervention_year``），比较：

- 终期（观测期末，第 ``years`` 年）指标：家庭净财富总量、五组净财富占比、
  中等收入组人口占比、累计所得税、累计公益捐赠、累计社保医保给付、收入与财富基尼；
- 等观察期限数据：对每个持续年数 ``h``，取“政策首次生效后第 h 个年末快照”
  （即快照年份 ``intervention_year + h``，要求不超过观测期）的同口径指标。

注意：终期指标同时混有“政策持续年数不同”和“实施时点不同”两种差异；
等持续年数块才能在同一持续年数下比较实施时点。本模块只提供数据，不作出
“政策越早实施越好”之类的结论；比较结果不是现实因果预测。
"""

from dataclasses import dataclass
from math import fsum

from reference.model import GROUPS

from .interaction_analysis import snapshot_metrics
from .simulation import Accounts, Scenario, policy_path
from .statistics import Metric

TIMING_NOTE = (
    "终期指标同时受政策持续年数与实施时点影响；等持续年数比较见 equal_duration。"
    "交互/政策效果仅为教学情景差异，不等同于现实因果结论，也不能据此断言越早实施越好。"
)


@dataclass(frozen=True)
class TimingCase:
    intervention_year: int
    first_affected_year: int
    policy_active_years_at_terminal: int
    terminal_year: int | None
    terminal: dict[str, Metric]
    equal_duration: tuple[tuple[int, dict[str, Metric]], ...]
    unavailable_horizons: tuple[int, ...]


@dataclass(frozen=True)
class TimingComparison:
    years: int
    horizons: tuple[int, ...]
    cases: tuple[TimingCase, ...]
    notes: str = TIMING_NOTE


def _metrics_at(path, index: int, baseline: Scenario, policy: Scenario,
                start: int, group_of) -> dict[str, Metric]:
    result = path[index]
    effective = baseline if result.year <= start else policy
    metrics = snapshot_metrics(result, effective, group_of)
    flows = {
        "cumulative_income_tax": "total:government_tax",
        "cumulative_donation": "total:donation",
        "cumulative_medical_transfer": "total:medical_transfer",
        "cumulative_charity_transfer": "total:charity_transfer",
    }
    summary: dict[str, Metric] = {
        "net_wealth": metrics["total:net_wealth"],
        "middle_population_share": metrics["total:middle_population_share"],
        "income_gini_pretax": metrics["total:income_gini_pretax"],
        "wealth_gini": metrics["total:wealth_gini"],
    }
    for group in GROUPS:
        summary[group + ":net_wealth_share"] = metrics[group + ":net_wealth_share"]
    for output_key, metric_key in flows.items():
        summary[output_key] = Metric(
            fsum(snapshot[metric_key].value for snapshot in (
                snapshot_metrics(path[position], baseline if path[position].year <= start else policy, group_of)
                for position in range(index + 1)
            )),
            "CNY",
        )
    return summary


def compare_timing(households, accounts, baseline, policy, years, *,
                   group_of=None, horizons=(5, 10, 20)) -> TimingComparison:
    """比较多个政策实施年份；返回终期指标与等持续年数指标。"""
    if not isinstance(baseline, Scenario) or not isinstance(policy, Scenario):
        raise ValueError("baseline and policy must be Scenario instances")
    if not isinstance(accounts, Accounts):
        raise ValueError("accounts must be an Accounts instance")
    try:
        starts = tuple(years)
    except TypeError:
        raise ValueError("years must be an iterable of intervention years") from None
    if any(type(start) is not int for start in starts):
        raise ValueError("intervention years must be integers")
    if len(set(starts)) != len(starts):
        raise ValueError("intervention years must be unique")
    for start in starts:
        if not 0 <= start <= baseline.years:
            raise ValueError("intervention year must lie within 0..years")
    try:
        horizon_values = tuple(horizons)
    except TypeError:
        raise ValueError("horizons must be an iterable of positive integers") from None
    if any(type(value) is not int or value < 1 for value in horizon_values):
        raise ValueError("horizons must be positive integers")
    if len(set(horizon_values)) != len(horizon_values):
        raise ValueError("horizons must be unique")
    household_list = tuple(households)
    if not household_list:
        raise ValueError("provide a nonempty household sample")
    if group_of is None:
        resolved_group_of = {household.id: household.group for household in household_list}
    else:
        resolved_group_of = dict(group_of)
        if set(resolved_group_of) != {household.id for household in household_list}:
            raise ValueError("group_of must provide exactly one group per household id")
        for group in resolved_group_of.values():
            if group not in GROUPS:
                raise ValueError("unknown group in group_of: " + str(group))
    accounts_copy = Accounts(accounts.medical, accounts.government, accounts.charity)
    cases = []
    for start in starts:
        path = policy_path(
            household_list, accounts_copy, baseline, policy, intervention_year=start)
        first_affected = start + 1
        active_years = max(0, baseline.years - start)
        terminal = {}
        terminal_year = None
        if path:
            terminal_year = path[-1].year
            terminal = _metrics_at(
                path, len(path) - 1, baseline, policy, start, resolved_group_of)
        equal_duration = []
        unavailable = []
        for horizon in sorted(horizon_values):
            target_year = start + horizon
            if target_year > baseline.years or target_year < 1:
                unavailable.append(horizon)
                continue
            equal_duration.append((
                horizon,
                _metrics_at(
                    path, target_year - 1, baseline, policy, start, resolved_group_of),
            ))
        cases.append(TimingCase(
            intervention_year=start,
            first_affected_year=first_affected,
            policy_active_years_at_terminal=active_years,
            terminal_year=terminal_year,
            terminal=terminal,
            equal_duration=tuple(equal_duration),
            unavailable_horizons=tuple(unavailable),
        ))
    return TimingComparison(
        years=baseline.years,
        horizons=tuple(sorted(horizon_values)),
        cases=tuple(cases),
    )
