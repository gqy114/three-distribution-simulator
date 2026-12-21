"""隔离的教学候选接口。所有收入锚点来自同一预设的未干预路径。"""

import json
from collections import OrderedDict
from typing import Literal

import numpy as np
from pydantic import Field, model_validator

from reference.model import GROUPS

from .presets import SIZES, VERSION, PresetRequest, expand_request
from .requests import Input
from .service import ALLOWED_CHANGES, build_policy_scenario
from .simulation import _check_shared_inputs, _policy_path, check_cancelled
from .vector import total


class Guarantee(Input):
    mode: Literal["L1", "L2", "L3"]
    standard: float = Field(ge=0)
    eligibility: Literal["A", "B", "C"]
    budget: Literal["F1", "F2", "F3"]
    fraction: float = Field(ge=0, le=1)

    @model_validator(mode="after")
    def validate_fraction(self):
        if self.budget == "F2" and self.fraction != 1:
            raise ValueError("F2 使用当年全部非专项税收")
        return self


class Trial(PresetRequest):
    grouping: Literal["G0", "G1", "G2", "G3", "G4", "G5"] = "G0"
    measure: Literal["A", "B", "C", "D"] = "C"
    guarantee: Guarantee | None = None
    fiscal: bool = False

    @model_validator(mode="after")
    def check_trial(self):
        if None in self.policy.model_dump(exclude_unset=True).values():
            raise ValueError("请省略未调整的参数")
        if (
            self.preset_id not in SIZES
            or self.preset_version != VERSION
            or self.intervention_year > self.years
        ):
            raise ValueError("请检查预设版本和干预年份")
        return self


def quantiles(x, w, q):
    order = np.argsort(x, kind="stable")
    c = np.cumsum(w[order])
    return x[order[np.searchsorted(c, np.asarray(q) * c[-1], side="left")]]


def factor(value, anchor):
    if anchor <= 0 or value <= 0:
        raise ValueError("非正指数或锚点不可用于门槛调整")
    return value / anchor


def allocate(required, w, budget):
    if not np.isfinite(required).all() or not np.isfinite(budget):
        raise ValueError("非有限低保需求或预算")
    demand = total(w * required)
    actual = required * (min(1.0, budget / demand) if demand else 0.0)
    # 舍入时向下收敛，绝不把财政尾差转为负余额。
    for _ in range(8):
        if total(w * actual) <= budget:
            break
        actual = np.nextafter(actual, 0.0)
    else:
        raise ArithmeticError("预算舍入异常")
    return actual, demand


def support_plan(spec, growth, ledger):
    def pay(t, s, opening, income, tax, saving, medical, charity):
        eligible = income if spec.eligibility == "A" else income - tax - saving
        if spec.eligibility == "C":
            eligible = eligible + medical + charity
        standard = spec.standard
        if spec.mode != "L1":
            standard = standard * s.population / s.weight
        if spec.mode == "L3":
            standard = standard * growth[t]
        required = np.maximum(0, standard - eligible)
        funds = 0.9 * total(s.weight * tax)
        if spec.budget == "F3":
            funds += opening.government
        budget = spec.fraction * funds
        actual, need = allocate(required, s.weight, budget)
        ledger[t] = (need, budget, total(s.weight[required > 0]))
        return actual

    return pay


def measure(f, people, kind):
    x = f["income"]
    if kind == "A":
        return x
    x = x - f["tax"]
    if kind == "B":
        return x
    x = x - f["donation"] + f["medical"] + f["charity"] + f.get("grant", 0.0)
    return x / people if kind == "D" else x


def index(x, w, mode):
    return quantiles(x, w, 0.5) if mode in ("G3", "G5") else np.average(x, weights=w)


def classify(x, cuts):
    return np.searchsorted(cuts, x, side="left")


def distribution(s, initial, current, x, wealth, cuts, full):
    w = s.weight

    def sums(a):
        return np.bincount(current, weights=a, minlength=5)

    n, p = sums(w), sums(s.population)
    weighted = w * wealth
    v = np.array([total(weighted[current == i]) for i in range(5)])
    means = (
        np.divide(sums(w * x), n, out=np.zeros(5), where=n > 0)
        if x is not None
        else None
    )
    matrix = np.bincount(5 * initial + current, weights=w, minlength=25).reshape(5, 5)
    if not (
        np.allclose(matrix.sum(0), n)
        and np.allclose(matrix.sum(1), np.bincount(initial, weights=w, minlength=5))
        and np.isclose(p.sum(), s.population.sum())
        and np.isclose(total(v), total(weighted), rtol=1e-12, atol=1e-6)
    ):
        raise ArithmeticError("迁移或分组总量不守恒")
    groups = [
        {
            "code": g,
            "households": n[i],
            "population": p[i],
            "populationShare": p[i] / p.sum(),
            "netWealth": v[i],
            "wealthShare": v[i] / v.sum() if v.sum() > 0 and min(v) >= 0 else None,
            "meanIncome": means[i] if n[i] and means is not None else None,
        }
        for i, g in enumerate(GROUPS)
    ]
    out = {
        "groups": groups,
        "thresholds": cuts.tolist() if cuts is not None else None,
        "middleShare": groups[2]["populationShare"],
        "up": np.triu(matrix, 1).sum(),
        "down": np.tril(matrix, -1).sum(),
        "same": matrix.trace(),
    }
    if full:
        out.update(matrix=matrix.tolist(), current_group=current.tolist())
    return out


def fiscal_row(r, opening, entry):
    h = r.households
    s = h.sample
    grant = h.fields.get("grant", np.zeros(len(h)))
    need, budget, eligible = entry
    paid = total(s.weight * grant)
    n = total(s.weight[grant > 0])
    return {
        "required": need,
        "budget": budget,
        "actual": paid,
        "eligible": eligible,
        "recipients": n,
        "people": total(s.population[grant > 0]),
        "meanPayment": paid / n if n else None,
        "unmet": need - paid,
        "coverage": paid / need if need else None,
        "reason": None if need else "无低保需求",
        "governmentOpening": opening.government,
        "governmentClosing": r.accounts.government,
        "tax": h.sum("tax"),
        "medicalAllocation": 0.1 * h.sum("tax"),
        "medicalPayment": h.sum("medical"),
        "medicalRecipients": total(s.weight[h.fields["medical"] > 0]),
        "medicalClosing": r.accounts.medical,
        "gifts": h.sum("donation"),
        "charityReceived": h.sum("charity"),
        "charityClosing": r.accounts.charity,
    }


def paths(q):
    req = expand_request(q)
    sample, opening, base = req.inputs()
    policy = build_policy_scenario(
        base, req.policy.domain(), allowed=ALLOWED_CHANGES, label="政策"
    )
    k = q.intervention_year
    _check_shared_inputs(sample, opening, base, policy, k)
    # 零年请求也只用首年基准作投影锚点，绝不输出未发生的流量。
    if not q.years:
        _, _, base = expand_request(q.model_copy(update={"years": 1})).inputs()
    baseline = _policy_path(sample, opening, base, base, 0, packed=True)
    s = baseline[0].households.sample
    means = [
        np.average(y.households.fields["income"], weights=s.weight) for y in baseline
    ]
    ledger = {}
    hook = (
        support_plan(q.guarantee, [factor(x, means[0]) for x in means], ledger)
        if q.guarantee
        else None
    )
    changed = (
        _policy_path(
            sample, opening, base, policy, k, baseline[:k], packed=True, support=hook
        )
        if q.years
        else ()
    )
    return opening, baseline, changed, ledger, req._identity[2]


def observe(q, data):
    opening, baseline, changed, ledger, checksum = data
    s = baseline[0].households.sample
    people = s.population / s.weight
    initial = np.array([GROUPS.index(g) for g in s.group])
    kind, mode = q.measure, q.grouping
    weights = s.population if kind == "D" else s.weight
    anchor = measure(baseline[0].households.fields, people, kind)
    cuts = quantiles(anchor, weights, [0.18, 0.45, 0.75, 0.92])
    wealth0 = np.array([h.savings for h in s.h]) + s.fixed - s.debt
    full = q.output_level == "full"
    out = {
        "version": "5.6A",
        "cacheScope": "full_response",
        "candidate": True,
        "sampleHash": checksum,
        "config": q.model_dump(exclude_none=True),
        "groupOrder": GROUPS,
    }
    if full:
        out.update(ids=s.ids, initial_group=initial.tolist())
    for name, path in (("baseline", baseline), ("intervention", changed)):
        rows = [
            dict(
                year=0,
                fiscal=None,
                reason="初始快照，无年度流量",
                **distribution(
                    s,
                    initial,
                    initial,
                    None,
                    wealth0,
                    cuts if mode != "G0" else None,
                    full,
                ),
            )
        ]
        previous = opening
        for t, r in enumerate(path[: q.years]):
            check_cancelled()
            f = r.households.fields
            x = measure(f, people, kind)
            scale = 1.0
            if mode in ("G2", "G3"):
                ref = baseline[t].households.fields["income"]
                scale = factor(
                    index(ref, s.weight, mode),
                    index(baseline[0].households.fields["income"], s.weight, mode),
                )
            elif mode in ("G4", "G5"):
                basis = kind if mode == "G5" else ("D" if kind == "D" else "C")
                scale = factor(
                    index(measure(f, people, basis), weights, mode),
                    index(
                        measure(baseline[0].households.fields, people, basis),
                        weights,
                        mode,
                    ),
                )
            bounds = cuts * scale if mode != "G0" else None
            current = initial if bounds is None else classify(x, bounds)
            row = distribution(s, initial, current, x, f["wealth"], bounds, full)
            row.update(
                year=t + 1,
                initialLowWealth=total((s.weight * f["wealth"])[s.low]),
                income=r.households.sum("income"),
                consumption=r.households.sum("consumption"),
            )
            if q.fiscal:
                row["fiscal"] = fiscal_row(
                    r,
                    previous,
                    ledger.get(t, (0.0, 0.0, 0.0))
                    if name == "intervention"
                    else (0.0, 0.0, 0.0),
                )
            previous = r.accounts
            rows.append(row)
        out[name] = rows
    return out


_cache = OrderedDict()


def encode_trial(q):
    key = ("5.6A", expand_request(q)._identity[2], q.model_dump_json())
    if q.cache and key in _cache:
        _cache.move_to_end(key)
        return _cache[key]
    raw = json.dumps(
        dict(observe(q, paths(q)), cache="miss" if q.cache else "off"),
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
    ).encode()
    if q.cache:
        _cache[key] = raw.replace(b'"cache":"miss"', b'"cache":"hit"')
        if len(_cache) > 2:
            _cache.popitem(last=False)
    return raw
