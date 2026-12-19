"""批量政策敏感性实验（第三阶段任务 11）。

- 不内置任何正式实验参数；每项实验由调用方显式提供唯一 ID、说明与变更集合。
- 变更键白名单见 ``ALLOWED_CHANGES``：税率、税档阈值/时间表、社保规则、捐赠强度与
  基准金额函数、公益流向、消费规则、财富收益基数、政策实施年份。未允许的键直接拒绝。
- 每个实验从同一初始家庭样本与账户独立运行，不共享可变状态；结果可复现。
- 记录相对基准情景**实际发生变化**的参数（配置级比较），并区分显式给出但值与基准
  相同的项（``ineffective_parameters``）；捐赠金额为回调函数时按对象身份比较。
- 返回终期指标（末年快照 + 累计流量）与可选年度聚合指标；不常驻逐户逐年对象。
- 非法情景在校验阶段整体拒绝，不产生部分结果。
"""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from math import fsum

from reference.model import GROUPS

from .interaction_analysis import snapshot_metrics
from .simulation import (
    Accounts,
    Scenario,
    _policy_path,
    _check_shared_inputs,
    validate_scenario,
)
from .statistics import Metric

ALLOWED_CHANGES = (
    "rates",
    "thresholds",
    "tax_threshold_schedule",
    "medical_standard",
    "medical_scope",
    "medical_surplus",
    "intensity",
    "donation_amount",
    "charity",
    "spending_fraction",
    "wealth_basis",
    "intervention_year",
)
_RULES_FIELDS = (
    "thresholds",
    "medical_standard",
    "medical_scope",
    "medical_surplus",
    "charity",
    "spending_fraction",
    "wealth_basis",
)
_SCENARIO_FIELDS = ("rates", "tax_threshold_schedule", "intensity", "donation_amount")
_FLOW_KEYS = (
    ("government_tax", "total:government_tax"),
    ("donation", "total:donation"),
    ("medical_transfer", "total:medical_transfer"),
    ("charity_transfer", "total:charity_transfer"),
)


@dataclass(frozen=True)
class ExperimentSpec:
    """一项实验：唯一 ID、说明与相对基准情景的显式变更。"""

    id: str
    description: str
    changes: Mapping[str, object] | tuple

    def __post_init__(self):
        if not isinstance(self.id, str) or not self.id.strip():
            raise ValueError("experiment id must be a non-empty string")
        if not isinstance(self.description, str):
            raise ValueError("experiment description must be a string")
        if isinstance(self.changes, Mapping):
            items = tuple(dict(self.changes).items())
        else:
            if isinstance(self.changes, (str, bytes)):
                raise ValueError("experiment changes must be a mapping or (name, value) pairs")
            try:
                items = tuple(self.changes)
            except TypeError:
                raise ValueError(
                    "experiment changes must be a mapping or (name, value) pairs") from None
        names = []
        normalized = []
        for item in items:
            try:
                name, value = item
            except (TypeError, ValueError):
                raise ValueError(
                    "experiment changes must be a mapping or (name, value) pairs") from None
            if not isinstance(name, str) or not name:
                raise ValueError("experiment change names must be non-empty strings")
            names.append(name)
            normalized.append((name, value))
        if len(set(names)) != len(names):
            raise ValueError("experiment changes contain duplicate parameter names")
        object.__setattr__(self, "changes", tuple(sorted(normalized, key=lambda pair: pair[0])))


@dataclass(frozen=True)
class ExperimentResult:
    id: str
    description: str
    requested_parameters: tuple[str, ...]
    changed_parameters: tuple[str, ...]
    ineffective_parameters: tuple[str, ...]
    intervention_year: int
    terminal_year: int | None
    terminal: dict[str, Metric]
    annual: tuple[dict[str, Metric], ...] | None


def _prepare(spec: ExperimentSpec, baseline: Scenario, default_intervention_year: int):
    changes = dict(spec.changes)
    unknown = sorted(set(changes) - set(ALLOWED_CHANGES))
    if unknown:
        raise ValueError(
            "实验 " + spec.id + " 包含未允许的参数: " + ", ".join(unknown))
    requested = tuple(sorted(changes))
    intervention = changes.pop("intervention_year", default_intervention_year)
    if type(intervention) is not int or not 0 <= intervention <= baseline.years:
        raise ValueError(
            "实验 " + spec.id + " 的 intervention_year 必须是 0.."
            + str(baseline.years) + " 的整数")
    scenario_changes = {
        name: value for name, value in changes.items() if name in _SCENARIO_FIELDS}
    rules_changes = {
        name: value for name, value in changes.items() if name in _RULES_FIELDS}
    leftover = set(changes) - set(scenario_changes) - set(rules_changes)
    if leftover:
        raise ValueError("实验 " + spec.id + " 包含未识别参数: " + ", ".join(sorted(leftover)))
    rules = replace(baseline.rules, **rules_changes) if rules_changes else baseline.rules
    policy = replace(baseline, rules=rules, **scenario_changes)
    validate_scenario(policy)
    changed = []
    for name in _RULES_FIELDS:
        if getattr(policy.rules, name) != getattr(baseline.rules, name):
            changed.append(name)
    for name in _SCENARIO_FIELDS:
        if getattr(policy, name) != getattr(baseline, name):
            changed.append(name)
    if intervention != default_intervention_year:
        changed.append("intervention_year")
    changed_tuple = tuple(sorted(changed))
    ineffective = tuple(
        name for name in requested
        if name not in changed_tuple
    )
    return {
        "policy": policy,
        "intervention_year": intervention,
        "changed": changed_tuple,
        "ineffective": ineffective,
        "requested": requested,
    }


def run_experiments(households, accounts, baseline, specs, *, intervention_year,
                    include_annual: bool = False,
                    group_of: Mapping[str, str] | None = None):
    """批量运行实验，返回与 ``specs`` 顺序一致的 ``ExperimentResult`` 元组。"""
    if not isinstance(baseline, Scenario):
        raise ValueError("baseline must be a Scenario")
    if type(intervention_year) is not int or not 0 <= intervention_year <= baseline.years:
        raise ValueError("intervention_year must be an integer within 0..years")
    specs = tuple(specs)
    for spec in specs:
        if not isinstance(spec, ExperimentSpec):
            raise ValueError("experiment specs must be ExperimentSpec instances")
    ids = [spec.id for spec in specs]
    if len(ids) != len(set(ids)):
        raise ValueError("experiment ids must be unique")
    sample = tuple(households)
    if not sample:
        raise ValueError("provide a nonempty household sample")
    sample_ids = {household.id for household in sample}
    if len(sample_ids) != len(sample):
        raise ValueError("household ids must be unique")
    if group_of is None:
        resolved_group_of = {household.id: household.group for household in sample}
    else:
        resolved_group_of = dict(group_of)
        if set(resolved_group_of) != sample_ids:
            raise ValueError("group_of must provide exactly one group per household id")
        for group in resolved_group_of.values():
            if group not in GROUPS:
                raise ValueError("unknown group in group_of: " + str(group))
    if not isinstance(accounts, Accounts):
        raise ValueError("accounts must be an Accounts instance")
    # 先全部校验，非法情景原子拒绝（不运行任何实验）
    prepared = [
        (spec, _prepare(spec, baseline, intervention_year)) for spec in specs
    ]
    prefix = ()
    common = min((info["intervention_year"] for _,info in prepared), default=0)
    shared_metrics = []
    if common:
        _check_shared_inputs(sample, accounts, baseline, baseline, common)
        prefix = _policy_path(sample, accounts, baseline, baseline, 0, stop=common)
        shared_metrics = [snapshot_metrics(row, baseline, resolved_group_of) for row in prefix]
    results = []
    for spec, info in prepared:
        policy = info["policy"]
        experiment_year = info["intervention_year"]
        _check_shared_inputs(sample, accounts, baseline, policy, experiment_year)
        path = _policy_path(sample, accounts, baseline, policy, experiment_year, prefix)
        year_metrics = list(shared_metrics)
        for result in path[common:]:
            effective = baseline if result.year <= experiment_year else policy
            year_metrics.append(snapshot_metrics(result, effective, resolved_group_of))
        terminal: dict[str, Metric] = {}
        if path:
            terminal.update(year_metrics[-1])
            terminal["cumulative_government_tax"] = Metric(
                fsum(metrics["total:government_tax"].value for metrics in year_metrics), "CNY")
            terminal["cumulative_donation"] = Metric(
                fsum(metrics["total:donation"].value for metrics in year_metrics), "CNY")
            terminal["cumulative_medical_transfer"] = Metric(
                fsum(metrics["total:medical_transfer"].value for metrics in year_metrics), "CNY")
            terminal["cumulative_charity_transfer"] = Metric(
                fsum(metrics["total:charity_transfer"].value for metrics in year_metrics), "CNY")
        annual = None
        if include_annual:
            annual = tuple(
                {"year": result.year, **metrics}
                for result, metrics in zip(path, year_metrics)
            )
        results.append(ExperimentResult(
            id=spec.id,
            description=spec.description,
            requested_parameters=info["requested"],
            changed_parameters=info["changed"],
            ineffective_parameters=info["ineffective"],
            intervention_year=experiment_year,
            terminal_year=path[-1].year if path else None,
            terminal=terminal,
            annual=annual,
        ))
    return tuple(results)
