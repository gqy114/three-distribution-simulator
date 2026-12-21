"""内置五档情景的 float64 批量年度结算。自定义回调仍走原标量路径。"""

from dataclasses import replace
from math import fsum, isclose
from types import MappingProxyType

import numpy as np

from reference.model import GROUPS
from reference.model import tax as reference_tax

from .consumption import consumption_fraction
from .formulas import five_bracket_tax
from .simulation import (
    Accounts,
    AnnualResult,
    CandidateYear,
    HouseholdAgent,
    HouseholdYear,
    check_cancelled,
)


def total(values):
    return fsum(values.tolist())


class Sample:
    def __init__(self, h, debt):
        self.h = h
        self.ids = [x.id for x in h]
        self.group = [x.group for x in h]
        self.groups = {g: np.flatnonzero(np.asarray(self.group) == g) for g in GROUPS}
        self.low = self.groups["low"]
        self.high = self.groups["high"]
        self.weight = np.array([x.weight for x in h], dtype=float)
        self.population = self.weight * np.array([x.people for x in h], dtype=float)
        self.labor = np.array([x.labor0 for x in h], dtype=float)
        self.fixed = np.array([x.fixed_assets for x in h], dtype=float)
        self.debt = np.array([debt[x.id] for x in h], dtype=float)
        self.eligible = total(self.weight[self.low])

        for a in (
            *self.groups.values(),
            self.weight,
            self.population,
            self.labor,
            self.fixed,
            self.debt,
        ):
            a.flags.writeable = False


def _snapshot(source, savings):
    """只在已验证年度列上构造新冻结对象。其余七个字段原样取自不可变期初样本。"""
    row = object.__new__(HouseholdAgent)
    assign = object.__setattr__
    assign(row, "id", source.id)
    assign(row, "group", source.group)
    assign(row, "people", source.people)
    assign(row, "weight", source.weight)
    assign(row, "labor0", source.labor0)
    assign(row, "savings", savings)
    assign(row, "fixed_assets", source.fixed_assets)
    assign(row, "epsilon", source.epsilon)
    return row


class Columns:
    """只供服务内固定分组摘要使用。领域接口及明细输出仍返回不可变逐户记录。"""

    def __init__(self, sample, fields):
        self.sample = sample
        self.fields = MappingProxyType(fields)
        for a in fields.values():
            a.flags.writeable = False

    def __len__(self):
        return len(self.sample.h)

    def __eq__(self, other):
        return (
            isinstance(other, Columns)
            and self.fields.keys() == other.fields.keys()
            and all(np.array_equal(v, other.fields[k]) for k, v in self.fields.items())
        )

    def sum(self, field):
        return total(self.sample.weight * self.fields[field])

    def unchanged(self, other, field):
        a, b = self.fields[field], other.fields[field]
        return bool(
            np.all(
                np.abs(a - b)
                <= np.maximum(1e-8, 1e-12 * np.maximum(np.abs(a), np.abs(b)))
            )
        )

    def materialize(self):
        s = self.sample
        f = self.fields
        h = map(_snapshot, s.h, f["savings"].tolist())
        cls = CandidateYear if "target" in f else HouseholdYear
        return tuple(
            map(
                cls,
                h,
                *(f[k].tolist() for k in cls.__dataclass_fields__ if k != "household"),
            )
        )

    def observations(self):
        s = self.sample
        f = self.fields
        w = s.weight
        values = {
            k: f[k] * w
            for k in (
                "savings",
                "income",
                "consumption",
                "tax",
                "donation",
                "medical",
                "charity",
            )
        }
        values.update(
            weight=w,
            population=s.population,
            fixed_assets=s.fixed * w,
            debt=(f["savings"] + s.fixed - f["wealth"]) * w,
            net_wealth=f["wealth"] * w,
        )
        return np.arange(len(self)), s.groups, values


def expand(path):
    return tuple(
        replace(y, households=y.households.materialize())
        if isinstance(y.households, Columns)
        else y
        for y in path
    )


def table(bounds, rates):
    offsets = np.array([0.0] + [five_bracket_tax(k, bounds, rates) for k in bounds])
    lower = np.array([0.0, *bounds])
    r = np.asarray(rates)

    def tax(x):
        i = np.searchsorted(bounds, x, side="left")
        return offsets[i] + r[i] * (x - lower[i])

    return tax


def audit(s, f, opening, closing, rules, bounds, rates):
    # 独立按边际区间复核每户，逐个税档与参考实现核对。
    x = np.maximum(0, f.get("pre_base", f["income"]) - f["donation"])
    knots = np.asarray([*bounds, bounds[-1] + 1.0])

    def slices(base):
        lower = 0.0
        due = np.zeros_like(base)
        for upper, r in zip((*bounds, float("inf")), rates, strict=True):
            due += r * np.maximum(0, np.minimum(base, upper) - lower)
            lower = upper
        return due

    if not np.array_equal(
        slices(knots), [reference_tax(k, rates, bounds) for k in knots.tolist()]
    ):
        raise ArithmeticError("tax table mismatch")
    expected = slices(x)
    if rules.candidate:
        expected += rules.candidate.capital_tax_rate * f["property_income"]
    if not np.all(
        np.abs(expected - f["tax"])
        <= np.maximum(1e-8, 1e-12 * np.maximum(np.abs(expected), np.abs(f["tax"])))
    ):
        raise ArithmeticError("household tax mismatch")
    w = s.weight
    revenue = fsum(
        (
            closing.government,
            -opening.government,
            closing.medical,
            -opening.medical,
            total(w * f["medical"]),
        )
    )
    if "grant" in f:
        revenue = fsum((revenue, total(w * f["grant"])))
    gifts = fsum((closing.charity, -opening.charity, total(w * f["charity"])))
    for name, amount in (("tax", revenue), ("donation", gifts)):
        if not isclose(total(w * f[name]), amount, rel_tol=1e-12, abs_tol=1e-6):
            raise ArithmeticError("weighted " + name + " mismatch")


def donation(s, scenario, pre, initial, income, capital, tax):
    c = scenario.rules.candidate
    high = s.high
    before = tax(pre)
    if c and c.donation_base_rate is not None:
        base = c.donation_base_rate * pre[high]
    else:
        base = np.full(
            len(high), dict(scenario.donation_amount.params)["amount"], dtype=float
        )
    desired = scenario.intensity * base
    if not np.isfinite(desired).all():
        raise ValueError("非法捐赠")
    reserve = c.minimum_consumption if c and c.priority == "basic_first" else 0
    liquid = 0 if reserve and not c.allow_savings_drawdown else initial[high]
    capacity = liquid + income[high] - before[high] - capital[high] - reserve
    gifts = np.zeros_like(pre)
    gifts[high] = np.minimum(desired, np.maximum(0, capacity))
    after = before.copy()
    after[high] = tax(np.maximum(0, pre[high] - gifts[high]))
    return base, gifts, after + capital, before - after


def settle(s, opening, paid, gifts, rules):
    tax = total(s.weight * paid)
    budget = opening.medical + 0.1 * tax
    pool = opening.charity + total(s.weight * gifts)
    medical = np.zeros_like(paid)
    charity = np.zeros_like(paid)
    m = g = 0.0
    if s.eligible:
        m = (
            budget
            if rules.medical_surplus == "redistribute_low"
            else min(budget, rules.medical_standard * s.eligible)
        )
        g = pool if rules.charity == "cash_equal_low" else 0.0
        medical[s.low] = m / s.eligible
        charity[s.low] = g / s.eligible
    return (
        Accounts(budget - m, opening.government + 0.9 * tax, pool - g),
        medical,
        charity,
    )


def consumption(resources, initial, fractions, c):
    positive = np.maximum(resources, 0)
    target = fractions * positive
    if c:
        target = np.maximum(target, c.minimum_consumption)
        available = initial + resources if c.allow_savings_drawdown else positive
        actual = np.minimum(target, np.maximum(0, available))
    else:
        actual = target
    # 与标量账本相同的三项精确求和，保留抵消后的尾数。
    savings = np.fromiter(
        map(fsum, zip(initial.tolist(), resources.tolist(), (-actual).tolist())),
        float,
        count=len(initial),
    )
    savings[(savings < 0) & (savings > -1e-9)] = 0
    if np.any(savings < 0):
        raise ArithmeticError("结算后现金不足")
    return target, actual, savings, np.maximum(0, actual - positive)


def property_flow(s, initial, basis):
    if basis == "fixed_assets":
        return 0.02 * s.fixed
    assets = initial + s.fixed
    if basis in ("assets", "gross_assets"):
        return 0.02 * assets
    net = assets - s.debt
    return 0.02 * (np.maximum(net, 0) if basis == "net_wealth" else net)


@np.errstate(over="raise", invalid="raise", divide="raise")
def run(
    sample, accounts, baseline, policy, switch, prefix, stop, debts, schedules, packed, *, support=None
):
    results = list(prefix)
    s = Sample(sample, debts)
    rows = prefix[-1].households if prefix else None
    if prefix:
        accounts = prefix[-1].accounts
    if isinstance(rows, Columns):
        initial = rows.fields["savings"]
    else:
        initial = np.asarray(
            [h.savings for h in sample]
            if not prefix
            else [r.household.savings for r in rows],
            dtype=float,
        )
    previous = last_table = None
    for t in range(len(prefix), stop):
        check_cancelled()
        cfg = policy if t >= switch else baseline
        schedule = schedules[int(t >= switch)]
        rules = cfg.rules
        c = rules.candidate
        bounds = tuple(rules.thresholds if schedule is None else schedule[t + 1])
        rates = tuple(cfg.rates)
        if last_table != (bounds, rates):
            tax = table(bounds, rates)
            last_table = bounds, rates
        if previous is not rules:
            fractions = np.empty(len(sample))
            for name, idx in s.groups.items():
                fractions[idx] = consumption_fraction(rules, name)
            previous = rules
        prop = property_flow(s, initial, rules.wealth_basis)
        labor = s.labor * (1.05**t)
        income = labor + prop
        pre = (
            income
            if rules.tax_base == "primary_income"
            else np.maximum(0, labor - c.allowance(t))
        )
        capital = prop * (c.capital_tax_rate if c else 0.0)
        base, gifts, paid, saving = donation(s, cfg, pre, initial, income, capital, tax)
        closing, medical, charity = settle(s, accounts, paid, gifts, rules)
        resources = income - paid - gifts + medical + charity
        grant = None
        if support is not None and t >= switch:
            grant = support(t, s, accounts, income, paid, saving, medical, charity)
            closing = replace(closing, government=closing.government-total(s.weight*grant))
            if closing.government < 0:
                raise ArithmeticError("低保预算透支")
            resources = resources + grant
        target, actual, savings, draw = consumption(resources, initial, fractions, c)
        wealth = savings + s.fixed - s.debt
        fields = dict(
            savings=savings,
            wealth=wealth,
            income=income,
            tax=paid,
            donation=gifts,
            medical=medical,
            charity=charity,
            consumption=actual,
        )
        if c:
            fields.update(
                property_income=prop,
                pre_base=pre,
                capital_tax=capital,
                tax_saving=saving,
                target=target,
                drawdown=draw,
                savings_change=savings - initial,
                opening_savings=initial,
            )
        if not all(np.isfinite(x).all() for x in fields.values()):
            raise ArithmeticError("非有限年度结果")
        if grant is not None:
            fields["grant"] = grant
        audit(s, fields, accounts, closing, rules, bounds, rates)
        change = total(s.weight * (savings - initial)) + closing.total - accounts.total
        expected = total(s.weight * (income - actual))
        if not isclose(change, expected, rel_tol=1e-12, abs_tol=1e-6):
            raise ArithmeticError("annual cash ledger does not balance")
        data = Columns(s, fields)
        results.append(
            AnnualResult(
                t + 1,
                data if packed else data.materialize(),
                closing,
                change - expected,
                tuple(zip((s.ids[i] for i in s.high), base.tolist(), strict=True)),
                (rules, rates, cfg.intensity, bounds),
                sample if not t else (),
                accounts if not t else None,
            )
        )
        accounts, initial = closing, savings
    return tuple(results)
