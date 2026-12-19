"""Application layer, including an opt-in two-entry baseline cache."""

import json
from collections import OrderedDict
from dataclasses import asdict
from hashlib import sha256

from .experiment_store import sample_checksum, sample_metadata
from .experiments import ALLOWED_CHANGES, ExperimentSpec, run_experiments
from .grouping import build_group_history
from .interaction_analysis import analyze_interaction, build_policy_scenario
from .parameters import capabilities, template_changes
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
from .statistics import Metric, statistics_timeline
from .teaching import differences, interpret, observe

VERSION = "phase4.1.1"


class Baselines:
    """Only used by the single calculation worker. Never store response dictionaries."""

    def __init__(self):
        self.paths = OrderedDict()
        self.responses = OrderedDict()

    def response(self, req):
        # 仅保存不可变字节，命中仍要求基准在缓存内。
        key = sha256(
            (
                VERSION + type(req).__name__ + req.model_dump_json(exclude_unset=True)
            ).encode()
        ).digest()
        if key in self.responses:
            base, raw = self.responses[key]
            if base in self.paths:
                self.responses.move_to_end(key)
                self.paths.move_to_end(base)
                return key, raw
        return key, None

    def remember(self, key, raw):
        if len(raw) > 16 * 1024**2 or not self.paths:
            return
        self.responses[key] = (next(reversed(self.paths)), raw)
        self.responses.move_to_end(key)
        while (
            len(self.responses) > 4
            or sum(len(v[1]) for v in self.responses.values()) > 16 * 1024**2
        ):
            self.responses.popitem(last=False)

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
        # 保守按每户年 768 字节另加原始样本空间计费，双条目合计预算 256 MiB。
        if len(sample) * (baseline.years + 1) * 768 > 256 * 1024**2:
            return path, "off"
        while (
            len(self.paths) >= 2
            or sum(
                len(p[0].households) * (len(p) + 1) for p in self.paths.values() if p
            )
            * 768
            + len(sample) * (baseline.years + 1) * 768
            > 256 * 1024**2
        ):
            self.paths.popitem(last=False)
        self.paths[key] = path
        return path, "miss"


def single_payload(sample, opening, base, path, grouping, initial, histories):
    history = build_group_history(sample, path, grouping, initial_incomes=initial)
    histories.append(history)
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
        if req.include_replay and req.output_level != "full":
            raise ValueError("复现配置仅支持完整结果")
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
    histories = []
    path, status = cache.get(req, sample, opening, base)
    if isinstance(req, Comparison):
        changed = _policy_path(sample, opening, base, policy, year, path[:year])
        result = comparison_from_paths(
            sample,
            opening,
            base,
            policy,
            path,
            changed,
            year,
            grouping,
            initial,
            histories,
        )
    else:
        result = single_payload(
            sample, opening, base, path, grouping, initial, histories
        )
    first = "baseline" if isinstance(req, Comparison) else "single"
    tracks = {
        first: observe(
            req, sample, base, base, base.years, path, result[first], histories[0]
        )
    }
    if isinstance(req, Comparison):
        tracks["intervention"] = observe(
            req,
            sample,
            base,
            policy,
            year,
            changed,
            result["intervention"],
            histories[1],
            result[first],
        )
        tracks["difference"] = differences(tracks[first], tracks["intervention"])
        result["interpretation"] = interpret(
            result[first], result["intervention"], grouping.mode != "fixed_initial"
        )
    if req.track:
        result["tracking"] = tracks
    result["capabilities"] = capabilities()
    result["cache"] = status
    if isinstance(req, Comparison) and req.include_replay:
        result["replay"] = {
            "request": req.model_dump(
                exclude_unset=True,
                exclude={"households", "cache", "track", "include_replay"},
            ),
            "externalHouseholdsChecksum": sample_checksum(sample, opening),
        }
    result["outputLevel"] = req.output_level
    result["metadata"] = {
        **sample_metadata(sample),
        "modelVersion": VERSION,
        "contractVersion": CONTRACT_VERSION,
        "sampleChecksum": sample_checksum(sample, opening),
        "householdCount": len(sample),
        "seed": req.seed,
        "period": [0, req.years],
        "grouping": req.grouping.model_dump(exclude_none=True),
        "statistics": "当年展示组，初始组判资格，期末净财富，初次收入为年度流量",
        "interventionYear": getattr(req, "intervention_year", None),
        "settings": public_settings(req),
    }
    for name, ledger in result["funding"].items():
        frames = result[name]
        frames[0]["socialSecurityFund"] = frames[0]["totalIncome"]
        frames[0]["socialSecurityUse"] = frames[0]["totalIncome"]
        frames[0]["medicalBalance"] = asdict(Metric(opening.medical, "CNY"))
        for frame, entry in zip(frames[1:], ledger, strict=True):
            gov = entry["government"]
            frame["socialSecurityFund"] = gov["newMedicalAllocation"]
            frame["socialSecurityUse"] = gov["medicalActualPayment"]
            frame["medicalBalance"] = gov["medicalClosingBalance"]
        if req.output_level == "summary":
            for frame in frames:
                frame.pop("charts", None)
                if frame["year"]:
                    obj = frame["inequality"]
                    frame["inequality"] = {
                        k: obj[k]
                        for k in (
                            "income_gini_pretax",
                            "income_gini_posttax",
                            "wealth_gini",
                        )
                    }
    if req.output_level == "summary" and isinstance(req, Comparison):
        result["policyEffects"].pop("initial_group")
        result["interpretation"]["items"] = [
            m for m in result["interpretation"]["items"] if m["year"] == req.years
        ]
        for annual in result["policyEffects"]["current_group"]:
            for group in annual["groups"]:
                for k in list(group):
                    if k not in (
                        "group",
                        "meanIncome",
                        "netWealthSharePp",
                        "meanNetWealth",
                    ):
                        del group[k]
    return result


def public_settings(req):
    data = req.model_dump(
        include={"baseline", "policy", "accounts", "template"}, exclude_unset=True
    )
    if isinstance(data["baseline"].get("donation_yuan"), dict):
        data["baseline"]["donation_yuan"] = {"requiresExternalTable": True}
    return data
