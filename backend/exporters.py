"""实验结果导出（第三阶段任务 14）。

导出到指定目录的六类文件（字段结构跨实验一致）：

- ``annual_statistics.csv``：年度聚合指标（长表：实验 × 年份 × 指标）
- ``group_statistics.csv``：五组统计（长表：实验 × 年份 × 组 × 指标）
- ``policy_effects.csv``：政策效果（政策干预情景 − 基准情景，按年 × 指标）
- ``interaction_effects.csv``：二次/三次分配交互效应（按年 × 指标）
- ``experiment_config.json``：完整实验配置（保存格式，见 experiment_store）
- ``aggregate_results.json``：聚合结果（终期指标、政策效果、交互效应、配置）

约定：CSV 使用 ``utf-8-sig``（兼容中文 Excel），每行带 ``unit`` 单位列；
不可用指标写空单元格并给出 ``available=false`` 与 ``reason``；零值写 ``0`` 且
``available=true``；**缺失**（指标键不存在）同样写空单元格，``reason`` 为 ``missing``，
与不可用原因区分。JSON 使用 ``allow_nan=False``，不出现 NaN/Infinity。
默认不导出逐户明细。
"""

import csv
import json
from pathlib import Path

from reference.model import GROUPS

from .experiment_store import ExperimentRecord
from .experiments import run_experiments
from .interaction_analysis import analyze_interaction, snapshot_metrics
from .simulation import Accounts, Scenario, policy_path, simulate
from .statistics import Metric

SCHEMA_VERSION = "1.0"
ANNUAL_FIELDS = (
    "experimentId", "description", "year", "metric", "unit",
    "value", "available", "reason",
)
GROUP_FIELDS = (
    "experimentId", "description", "year", "group", "metric", "unit",
    "value", "available", "reason",
)
EFFECT_FIELDS = (
    "experimentId", "description", "year", "metric", "unit",
    "baseline", "baselineAvailable", "intervention", "interventionAvailable",
    "effect", "effectUnit", "effectAvailable", "effectReason",
)
INTERACTION_FIELDS = (
    "experimentId", "description", "year", "metric", "valueUnit", "differenceUnit",
    "baseline", "baselineAvailable", "eSecondary", "eThird", "eJoint",
    "interaction", "interactionAvailable", "interactionReason",
)


def _cell_number(metric: Metric | None) -> str:
    if metric is None or not metric.available or metric.value is None:
        return ""
    return format(float(metric.value), ".12g")


def _metric_json(metric: Metric) -> dict:
    return {
        "value": metric.value,
        "unit": metric.unit,
        "available": metric.available,
        "reason": metric.reason,
    }


def _write_csv(path: Path, fieldnames, rows) -> Path:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    return path


def _annual_metric_row(experiment_id: str, description: str, year: int,
                       key: str, metric: Metric) -> dict:
    return {
        "experimentId": experiment_id,
        "description": description,
        "year": year,
        "metric": key,
        "unit": metric.unit,
        "value": _cell_number(metric),
        "available": "true" if metric.available else "false",
        "reason": "" if metric.available else (metric.reason or "unavailable"),
    }


def write_annual_statistics_csv(path, results) -> Path:
    """年度聚合指标长表；需要 ``ExperimentResult.annual``（include_annual=True）。"""
    rows = []
    for result in results:
        if result.annual is None:
            raise ValueError("annual metrics are required (include_annual=True)")
        for year_metrics in result.annual:
            year = year_metrics["year"]
            for key in sorted(year_metrics):
                if key == "year":
                    continue
                rows.append(_annual_metric_row(
                    result.id, result.description, year, key, year_metrics[key]))
    return _write_csv(Path(path), ANNUAL_FIELDS, rows)


def write_group_statistics_csv(path, results) -> Path:
    """五组统计长表（组净财富、组户均收入、组净财富占比）。"""
    rows = []
    group_metric_suffixes = ("net_wealth", "mean_income", "net_wealth_share")
    for result in results:
        if result.annual is None:
            raise ValueError("annual metrics are required (include_annual=True)")
        for year_metrics in result.annual:
            year = year_metrics["year"]
            for group in GROUPS:
                for suffix in group_metric_suffixes:
                    key = group + ":" + suffix
                    metric = year_metrics.get(key)
                    if metric is None:
                        rows.append({
                            "experimentId": result.id, "description": result.description,
                            "year": year, "group": group, "metric": suffix,
                            "unit": "", "value": "", "available": "false",
                            "reason": "missing",
                        })
                        continue
                    rows.append({
                        "experimentId": result.id,
                        "description": result.description,
                        "year": year,
                        "group": group,
                        "metric": suffix,
                        "unit": metric.unit,
                        "value": _cell_number(metric),
                        "available": "true" if metric.available else "false",
                        "reason": "" if metric.available else (metric.reason or "unavailable"),
                    })
    return _write_csv(Path(path), GROUP_FIELDS, rows)


def _difference(first: Metric, second: Metric, *, share: bool) -> Metric:
    unit = "percentage_point" if share else first.unit
    if not first.available or not second.available:
        reasons = []
        for metric in (first, second):
            if not metric.available and metric.reason and metric.reason not in reasons:
                reasons.append(metric.reason)
        return Metric.unavailable(unit, "；".join(reasons) or "指标不可用")
    scale = 100.0 if share else 1.0
    return Metric((first.value - second.value) * scale, unit)


def _policy_effect_rows(experiment_id: str, description: str, baseline, policy,
                        baseline_path, policy_path_results, intervention_year,
                        group_of):
    rows = []
    for base_result, policy_result in zip(baseline_path, policy_path_results):
        year = policy_result.year
        effective = baseline if year <= intervention_year else policy
        z0 = snapshot_metrics(base_result, baseline, group_of)
        z1 = snapshot_metrics(policy_result, effective, group_of)
        for key in sorted(set(z0) | set(z1)):
            m0 = z0.get(key)
            m1 = z1.get(key)
            if m0 is None or m1 is None:
                rows.append({
                    "experimentId": experiment_id, "description": description,
                    "year": year, "metric": key, "unit": "",
                    "baseline": "", "baselineAvailable": "false",
                    "intervention": "", "interventionAvailable": "false",
                    "effect": "", "effectUnit": "", "effectAvailable": "false",
                    "effectReason": "missing",
                })
                continue
            share = key.endswith("_share")
            effect = _difference(m1, m0, share=share)
            rows.append({
                "experimentId": experiment_id,
                "description": description,
                "year": year,
                "metric": key,
                "unit": m0.unit,
                "baseline": _cell_number(m0),
                "baselineAvailable": "true" if m0.available else "false",
                "intervention": _cell_number(m1),
                "interventionAvailable": "true" if m1.available else "false",
                "effect": _cell_number(effect),
                "effectUnit": effect.unit,
                "effectAvailable": "true" if effect.available else "false",
                "effectReason": "" if effect.available else (effect.reason or "unavailable"),
            })
    return rows


def write_policy_effects_csv(path, baseline_path_results, policy_path_results, *,
                             baseline, policy, intervention_year,
                             group_of, experiment_id="policy",
                             description="政策干预情景 − 基准情景") -> Path:
    if len(baseline_path_results) != len(policy_path_results):
        raise ValueError("baseline and policy paths must have the same length")
    rows = _policy_effect_rows(
        experiment_id, description, baseline, policy,
        baseline_path_results, policy_path_results, intervention_year, group_of)
    return _write_csv(Path(path), EFFECT_FIELDS, rows)


def write_interaction_effects_csv(path, report, *, experiment_id="interaction",
                                  description="二次分配与第三次分配交互效应") -> Path:
    rows = []
    for year in report.years:
        for term in year.terms:
            rows.append({
                "experimentId": experiment_id,
                "description": description,
                "year": year.year,
                "metric": term.key,
                "valueUnit": term.value_unit,
                "differenceUnit": term.difference_unit,
                "baseline": _cell_number(term.baseline),
                "baselineAvailable": "true" if term.baseline.available else "false",
                "eSecondary": _cell_number(term.e_secondary),
                "eThird": _cell_number(term.e_third),
                "eJoint": _cell_number(term.e_joint),
                "interaction": _cell_number(term.interaction),
                "interactionAvailable": "true" if term.interaction.available else "false",
                "interactionReason": (
                    "" if term.interaction.available
                    else (term.interaction.reason or "unavailable")),
            })
    return _write_csv(Path(path), INTERACTION_FIELDS, rows)


def _write_json(path: Path, payload) -> Path:
    text = json.dumps(payload, ensure_ascii=False, allow_nan=False, indent=2)
    path.write_text(text + "\n", encoding="utf-8")
    return path


def write_experiment_config_json(path, record) -> Path:
    if isinstance(record, ExperimentRecord):
        payload = record.to_dict()
    elif isinstance(record, dict):
        payload = record
    else:
        raise ValueError("record must be an ExperimentRecord or a dict")
    return _write_json(Path(path), payload)


def write_aggregate_results_json(path, payload) -> Path:
    if not isinstance(payload, dict):
        raise ValueError("aggregate payload must be a dict")
    return _write_json(Path(path), payload)


def export_experiment_bundle(directory, *, record: ExperimentRecord, households,
                             accounts, policy, intervention_year, specs=(),
                             secondary_changes=None, third_changes=None,
                             group_of=None) -> dict:
    """一次导出六类文件，返回 ``{文件名: Path}``。

    ``record`` 提供基准情景、样本摘要与分组配置；实验、政策效果与交互效应共用同一
    初始样本与账户；不导出逐户明细。
    """
    if not isinstance(record, ExperimentRecord):
        raise ValueError("record must be an ExperimentRecord")
    if not isinstance(policy, Scenario):
        raise ValueError("policy must be a Scenario")
    if not isinstance(accounts, Accounts):
        raise ValueError("accounts must be an Accounts instance")
    baseline = record.build_scenario()
    if baseline.years != policy.years:
        raise ValueError("policy scenario horizon must match experiment record")
    households = tuple(households)
    if not households:
        raise ValueError("provide a nonempty household sample")
    if group_of is None:
        resolved_group_of = {household.id: household.group for household in households}
    else:
        resolved_group_of = dict(group_of)
        if set(resolved_group_of) != {household.id for household in households}:
            raise ValueError("group_of must provide exactly one group per household id")
    target = Path(directory)
    target.mkdir(parents=True, exist_ok=True)
    results = run_experiments(
        households, accounts, baseline, tuple(specs),
        intervention_year=intervention_year, include_annual=True,
        group_of=resolved_group_of)
    baseline_path = simulate(households, accounts, baseline)
    comparison_path = policy_path(
        households, accounts, baseline, policy, intervention_year=intervention_year)
    report = analyze_interaction(
        households, accounts, baseline, intervention_year=intervention_year,
        secondary_changes=secondary_changes, third_changes=third_changes,
        group_of=resolved_group_of)
    paths = {}
    paths["annual_statistics.csv"] = write_annual_statistics_csv(
        target / "annual_statistics.csv", results)
    paths["group_statistics.csv"] = write_group_statistics_csv(
        target / "group_statistics.csv", results)
    paths["policy_effects.csv"] = write_policy_effects_csv(
        target / "policy_effects.csv", baseline_path, comparison_path,
        baseline=baseline, policy=policy, intervention_year=intervention_year,
        group_of=resolved_group_of)
    paths["interaction_effects.csv"] = write_interaction_effects_csv(
        target / "interaction_effects.csv", report)
    paths["experiment_config.json"] = write_experiment_config_json(
        target / "experiment_config.json", record)
    experiments_payload = []
    for result in results:
        experiments_payload.append({
            "id": result.id,
            "description": result.description,
            "requestedParameters": list(result.requested_parameters),
            "changedParameters": list(result.changed_parameters),
            "ineffectiveParameters": list(result.ineffective_parameters),
            "interventionYear": result.intervention_year,
            "terminalYear": result.terminal_year,
            "terminal": {
                key: _metric_json(metric) for key, metric in sorted(result.terminal.items())
            },
            "annual": [
                {
                    "year": year_metrics["year"],
                    "metrics": {
                        key: _metric_json(metric)
                        for key, metric in sorted(year_metrics.items()) if key != "year"
                    },
                }
                for year_metrics in (result.annual or ())
            ],
        })
    interaction_payload = {
        "interventionYear": report.intervention_year,
        "scenarios": list(report.scenarios),
        "secondaryParameters": list(report.secondary_parameters),
        "thirdParameters": list(report.third_parameters),
        "years": [
            {
                "year": year.year,
                "terms": {
                    term.key: {
                        "valueUnit": term.value_unit,
                        "differenceUnit": term.difference_unit,
                        "baseline": _metric_json(term.baseline),
                        "eSecondary": _metric_json(term.e_secondary),
                        "eThird": _metric_json(term.e_third),
                        "eJoint": _metric_json(term.e_joint),
                        "interaction": _metric_json(term.interaction),
                    }
                    for term in year.terms
                },
            }
            for year in report.years
        ],
    }
    aggregate = {
        "schemaVersion": SCHEMA_VERSION,
        "years": baseline.years,
        "interventionYear": intervention_year,
        "units": {
            "money": "CNY",
            "shares": "ratio",
            "shareDifferences": "percentage_point",
            "flows": "CNY/year",
            "wealthBasis": "net_wealth",
        },
        "initialSample": {
            "id": record.initial_sample_id,
            "checksum": record.initial_sample_checksum,
            "householdCount": record.household_count,
        },
        "policyEffects": {
            "experimentId": "policy",
            "description": "政策干预情景 − 基准情景",
            "byYear": [
                {"year": result.year, "metrics": {
                    key: _metric_json(metric)
                    for key, metric in sorted(snapshot_metrics(
                        result, baseline if result.year <= intervention_year else policy,
                        resolved_group_of).items())
                }}
                for result in comparison_path
            ],
        },
        "interaction": interaction_payload,
        "experiments": experiments_payload,
    }
    paths["aggregate_results.json"] = write_aggregate_results_json(
        target / "aggregate_results.json", aggregate)
    return paths
