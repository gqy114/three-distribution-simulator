"""B3 教学候选：独立端点和缓存，沿用 B2 样本与批量结算。"""

import json
from collections import OrderedDict
from typing import Literal

import numpy as np
from pydantic import Field, model_validator

from reference.model import GROUPS

from .candidates import (
    Guarantee,
    classify,
    distribution,
    factor,
    fiscal_row,
    measure,
    quantiles,
    support_plan,
)
from .presets import B2, VERSION, Policy, PresetRequest, expand_request, template
from .requests import Input, Year
from .service import ALLOWED_CHANGES, build_policy_scenario
from .simulation import _check_shared_inputs, _policy_path, check_cancelled
from .vector import total

ID = "classroom_b3_candidate"
MODEL = "5.6B-1"
STANDARD = 16784.10515616


class B3(Input):
    preset_id: Literal["classroom_b3_candidate"] = ID
    preset_version: Literal["5.6B-1"] = MODEL
    years: Year = 50
    intervention_year: Year = 15
    policy: Policy = Field(default_factory=Policy)
    baseline_mig: bool = True
    policy_mig: bool | None = None
    standard: float = Field(default=STANDARD, ge=0, le=1e12)
    budget: Literal["F1", "F2", "F3"] = "F2"
    fraction: float = Field(default=1.0, ge=0, le=1)
    grouping: Literal["D_prime", "G2D", "G3D", "G2C", "G0"] = "D_prime"
    output_level: Literal["summary", "full"] = "summary"
    cache: bool = False

    @model_validator(mode="after")
    def validate_b3(self):
        if (
            self.intervention_year > self.years
            or None in self.policy.model_dump(exclude_unset=True).values()
        ):
            raise ValueError("检查干预年，省略未调整的政策字段")
        if self.budget == "F2" and self.fraction != 1:
            raise ValueError("F2 需使用全部当年非专项额度")
        return self


def catalog_b3():
    return {
        "preset_id": ID,
        "preset_version": MODEL,
        "sample_hash": template(B2)._identity[2],
        "source": B2,
        "source_version": VERSION,
        "synthetic": True,
        "teacher_confirmed": False,
        "status": "candidate",
        "defaults": B3().model_dump(exclude_none=True),
        "baseline": template(B2).baseline.model_dump(exclude_none=True),
    }


def support(standard, budget, fraction, growth, ledger):
    return support_plan(
        Guarantee(
            mode="L3",
            standard=standard,
            eligibility="B",
            budget=budget,
            fraction=fraction,
        ),
        growth,
        ledger,
    )


def paths_b3(q):
    k = q.intervention_year
    request = expand_request(
        PresetRequest(
            preset_id=B2,
            preset_version=VERSION,
            years=max(q.years, 1),
            intervention_year=k,
            policy=q.policy,
        )
    )
    sample, opening, base = request.inputs()
    policy = build_policy_scenario(
        base, request.policy.domain(), allowed=ALLOWED_CHANGES, label="政策"
    )
    _check_shared_inputs(sample, opening, base, policy, k)
    # 预先计算无低保参考指数，政策路径、当年低保均无法改变它。
    ref = _policy_path(sample, opening, base, base, 0, packed=True)
    anchor = ref[0].households.sum("income")
    growth = [factor(r.households.sum("income"), anchor) for r in ref]
    before = {}
    baseline = (
        _policy_path(
            sample,
            opening,
            base,
            base,
            0,
            packed=True,
            support=support(STANDARD, "F2", 1.0, growth, before),
        )
        if q.baseline_mig
        else ref
    )
    active = q.baseline_mig if q.policy_mig is None else q.policy_mig
    after = {t: v for t, v in before.items() if t < k}
    hook = support(q.standard, q.budget, q.fraction, growth, after) if active else None
    policy_path = _policy_path(
        sample, opening, base, policy, k, baseline[:k], packed=True, support=hook
    )
    return opening, growth, baseline, policy_path, before, after, active


def per_person(x, s):
    return factor(total(s.weight * x), total(s.population))


def summarize(s, initial, current, x, wealth, cuts, full, cash):
    row = distribution(s, initial, current, x, wealth, cuts, full)
    for i, g in enumerate(row["groups"]):
        g["householdShare"] = g["households"] / total(s.weight)
        mask = current == i
        g["disposablePerPerson"] = (
            total(s.weight[mask] * cash[mask]) / g["population"]
            if cash is not None and g["population"]
            else None
        )
    return row


def compute(q):
    opening, growth, base, policy, pre, post, active = paths_b3(q)
    s = base[0].households.sample
    initial = np.array([GROUPS.index(g) for g in s.group])
    people = s.population / s.weight
    wealth0 = np.array([h.savings for h in s.h]) + s.fixed - s.debt
    full = q.output_level == "full"
    kind = "C" if q.grouping == "G2C" else "D"
    anchors = measure(base[0].households.fields, people, kind)
    cuts = quantiles(
        anchors, s.weight if kind == "C" else s.population, [0.18, 0.45, 0.75, 0.92]
    )

    def level(r):
        f = r.households.fields
        if q.grouping == "D_prime":
            return per_person(measure(f, people, "C"), s)
        if q.grouping == "G3D":
            return quantiles(f["income"], s.weight, 0.5)
        return np.average(f["income"], weights=s.weight)

    levels = [factor(level(r), level(base[0])) for r in base]
    out = {
        "version": MODEL,
        "candidate": True,
        "sampleHash": template(B2)._identity[2],
        "cacheScope": "full_response",
        "config": q.model_dump(exclude_none=True),
        "groupOrder": GROUPS,
    }
    if full:
        out.update(ids=s.ids, initial_group=initial.tolist())
    for name, path, ledger in (("baseline", base, pre), ("intervention", policy, post)):
        zero = summarize(
            s,
            initial,
            initial,
            None,
            wealth0,
            None if q.grouping == "G0" else cuts,
            full,
            None,
        )
        zero.update(
            year=0,
            fiscal=None,
            initialGroups=zero["groups"],
            reason="初始存量，门槛仅为基准首年投影",
            income=None,
            disposable=None,
            consumption=None,
            netWealth=total(wealth0 * s.weight),
        )
        rows = [zero]
        previous = opening
        for t, r in enumerate(path[: q.years]):
            check_cancelled()
            f = r.households.fields
            cash = measure(f, people, "C")
            x = cash if kind == "C" else cash / people
            bounds = cuts * levels[t] if q.grouping != "G0" else None
            current = classify(x, bounds) if bounds is not None else initial
            row = summarize(s, initial, current, x, f["wealth"], bounds, full, cash)
            fixed = summarize(s, initial, initial, x, f["wealth"], None, False, cash)
            adjusted = name == "intervention" and t >= q.intervention_year
            enabled = active if adjusted else q.baseline_mig
            row.update(
                year=t + 1,
                initialGroups=fixed["groups"],
                income=r.households.sum("income"),
                disposable=total(s.weight * cash),
                netWealth=r.households.sum("wealth"),
                consumption=r.households.sum("consumption"),
                thresholdIndex=levels[t] if bounds is not None else None,
                standardIndex=growth[t],
                standard=(q.standard if adjusted else STANDARD) * growth[t]
                if enabled
                else None,
                fiscal=fiscal_row(r, previous, ledger.get(t, (0.0, 0.0, 0.0))),
            )
            rows.append(row)
            previous = r.accounts
        out[name] = rows
    return out


_cache = OrderedDict()


def encode_b3(q):
    key = (
        MODEL,
        VERSION,
        template(B2)._identity[2],
        "baseline_year1",
        q.model_dump_json(exclude_none=True),
    )
    if q.cache and key in _cache:
        _cache.move_to_end(key)
        return _cache[key]
    result = compute(q)

    def dump(status):
        return json.dumps(
            {**result, "cache": status},
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        ).encode()

    if q.cache:
        _cache[key] = dump("hit")
        if len(_cache) > 2:
            _cache.popitem(last=False)
    return dump("miss" if q.cache else "off")
