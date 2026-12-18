"""Application layer, including an opt-in two-entry baseline cache."""

import json
from collections import OrderedDict
from dataclasses import asdict
from hashlib import sha256

from .experiments import ALLOWED_CHANGES, ExperimentSpec, run_experiments
from .grouping import build_group_history
from .interaction_analysis import analyze_interaction, build_policy_scenario
from .parameters import template_changes
from .policy_analysis import government_and_charity_details
from .requests import Batch, Comparison, Interaction, Run
from .serialization import (
    CONTRACT_VERSION,
    _funding_payload,
    _snapshot_payload,
    _tax_thresholds_payload,
    comparison_from_paths,
)
from .simulation import _check_shared_inputs, _policy_path, simulate
from .statistics import statistics_timeline
from .teaching import differences, interpret, observe

VERSION = "phase4.1"


class Baselines:
    """Only used by the single calculation worker. Never store response dictionaries."""

    def __init__(self):
        self.paths = OrderedDict()

    def get(self, request, sample, accounts, baseline):
        if not request.cache:
            return simulate(sample, accounts, baseline), "off"
        fields = set(Run.model_fields) - {"mode", "cache", "track"}
        data = request.model_dump(include=fields, exclude_unset=True)
        key = sha256(
            json.dumps([VERSION, data], sort_keys=True, allow_nan=False).encode()
        ).digest()
        if key in self.paths:
            self.paths.move_to_end(key)
            return self.paths[key], "hit"
        path = simulate(sample, accounts, baseline)
        if len(self.paths) >= 2:
            self.paths.popitem(last=False)
        self.paths[key] = path
        return path, "miss"


def single_payload(sample, opening, base, path, grouping, initial):
    history = build_group_history(sample, path, grouping, initial_incomes=initial)
    stats = statistics_timeline(
        sample, path, debt_half_width=base.rules.debt_half_width, group_history=history
    )
    frames = [
        _snapshot_payload(s, g, _tax_thresholds_payload(base, s.year))
        for s, g in zip(stats, history)
    ]
    funding = []
    for result in path:
        funding.append(
            _funding_payload(
                government_and_charity_details(
                    result, opening, medical_standard=base.rules.medical_standard
                )
            )
        )
        opening = result.accounts
    return {
        "contractVersion": CONTRACT_VERSION,
        "scenario": "single",
        "single": frames,
        "units": {
            "money": "wan-yuan",
            "population": "person",
            "households": "household",
            "shares": "ratio",
            "taxRates": "ratio",
        },
        "funding": {"single": funding},
        "gdp": {"available": False, "value": None, "reason": "未建立 GDP 核算"},
    }


def calculate(req, cache):
    sample, opening, base = req.inputs()
    grouping = req.grouping.domain()
    initial = req.initial_incomes
    if grouping.mode != "fixed_initial" and (
        not initial or set(initial) != {h.id for h in sample}
    ):
        raise ValueError("动态分组需要完整初始收入")
    if isinstance(req, (Batch, Interaction)):
        if grouping.mode != "fixed_initial" or req.track or req.cache:
            raise ValueError("批量与交互仅支持初始组，不启用追踪或缓存")
        year = req.intervention_year
        _check_shared_inputs(sample, opening, base, base, year)
        if isinstance(req, Batch):
            specs = []
            for exp in req.experiments:
                changes = exp.changes.domain()
                if exp.intervention_year is not None:
                    changes["intervention_year"] = exp.intervention_year
                specs.append(ExperimentSpec(exp.id, exp.id, changes))
            results = run_experiments(
                sample, opening, base, specs, intervention_year=year
            )
            return {"experiments": [asdict(x) for x in results]}
        report = analyze_interaction(
            sample,
            opening,
            base,
            intervention_year=year,
            secondary_changes=req.secondary.domain(),
            third_changes=req.third.domain(),
        )
        result = asdict(report)
        result["interpretation"] = [
            {
                "year": y.year,
                "metric": t.key,
                "difference": t.interaction.value,
                "unit": t.difference_unit,
                "text": f"第{y.year}年模拟中，税收与捐赠政策对{label}的交互效应为{t.interaction.value:+.4g}元。",
            }
            for y in report.years
            for t in y.terms
            for key, label in (
                ("total:government_tax", "所得税"),
                ("total:donation", "捐赠额"),
            )
            if t.key == key and t.interaction.available
        ]
        return result

    if isinstance(req, Comparison):
        changes = req.policy.domain()
        if req.template == "timing":
            # Only change the switch year while keeping the supplied intervention fixed.
            if not changes:
                raise ValueError("请提供待移动的政策")
        elif req.template:
            template_changes(req.template, changes, base)
        policy = build_policy_scenario(
            base, changes, allowed=ALLOWED_CHANGES, label="政策"
        )
        year = req.intervention_year
        _check_shared_inputs(sample, opening, base, policy, year)
    path, status = cache.get(req, sample, opening, base)
    if isinstance(req, Comparison):
        changed = _policy_path(sample, opening, base, policy, year, path[:year])
        result = comparison_from_paths(
            sample, opening, base, policy, path, changed, year, grouping, initial
        )
    else:
        result = single_payload(sample, opening, base, path, grouping, initial)
    first = "baseline" if isinstance(req, Comparison) else "single"
    tracks = {first: observe(req, sample, base, base, base.years, path, result[first])}
    if isinstance(req, Comparison):
        tracks["intervention"] = observe(
            req, sample, base, policy, year, changed, result["intervention"]
        )
        tracks["difference"] = differences(tracks[first], tracks["intervention"])
        result["interpretation"] = interpret(
            result[first], result["intervention"], grouping.mode != "fixed_initial"
        )
    if req.track:
        result["tracking"] = tracks
    result["capabilities"] = {
        "supportedParameters": ["scenario", "strength", "intervention"]
    }
    result["cache"] = status
    return result
