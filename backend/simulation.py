"""显式配置的现金转移情景接口。金额以元计，权重为代表户数。

两条路径的语义：基准情景（baseline）维持干预前规则且从不调整；政策干预情景
（policy）自 ``intervention_year`` 起改用另一套规则。``"no_redistribution"``
只是敏感性情景（关掉二次与三次分配），不是基准情景。金额单位元，权重为代表户数。
"""
from contextvars import ContextVar
from bisect import bisect_left
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from math import fsum, isclose, isfinite

from reference import model as reference

from .candidate import Candidate, consume, property_income
from .consumption import (
    ConsumptionPolicy,
    consumption_fraction,
    normalise_spending_fraction,
)
from .formulas import five_bracket_tax, initial_debt
from .thresholds import normalise_tax_schedule, validate_tax_thresholds


# 年份语义（须与前端 frontend/src/domain/timeline.ts 保持一致）：
#   t = 0..years-1 是年度计算索引，年末快照编号 year = t + 1；
#   第 t 年的劳动收入 = labor0 * 1.05 ** t，所以第 1 个年末快照只含 0 次复利增长；
#   政策干预情景自 t = intervention_year 起换用政策规则，
#   首个可能出现政策效果的年末快照是 intervention_year + 1；
#   intervention_year = 0 表示从第 1 个年末快照起生效，= years 表示观测期内不生效。
def first_affected_snapshot(intervention_year: int) -> int:
    """政策干预情景中首个可能受影响的年末快照编号。"""
    if type(intervention_year) is not int or intervention_year < 0:
        raise ValueError("intervention_year must be a non-negative integer")
    return intervention_year + 1


@dataclass(frozen=True, slots=True)
class HouseholdAgent:
    id: str
    group: str
    people: int
    weight: float
    labor0: float
    savings: float
    fixed_assets: float
    epsilon: float  # 调用方提供初始抽样值；无扰动也需显式传零

    def __post_init__(self):
        reference.validate_group(self.group)
        if not self.id or type(self.people) is not int or self.people < 1:
            raise ValueError("invalid household identity or population")
        if not isfinite(self.weight) or self.weight <= 0:
            raise ValueError("invalid household weight")
        if not (isfinite(self.labor0) and self.labor0 >= 0 and isfinite(self.savings) and self.savings >= 0
                and isfinite(self.fixed_assets) and self.fixed_assets >= 0):
            raise ValueError("invalid household stocks or labor income")


@dataclass(frozen=True)
class Accounts:
    medical: float
    government: float
    charity: float

    def __post_init__(self):
        if any(not isfinite(v) or v < 0 for v in vars(self).values()):
            raise ValueError("invalid account balance")

    @property
    def total(self):
        return self.medical + self.government + self.charity


@dataclass(frozen=True)
class Rules:
    thresholds: tuple | None = None
    wealth_basis: str | None = None
    debt_half_width: float | None = None
    tax_base: str | None = None
    deduction: str | None = None
    tax_schedule: str | None = None
    medical_standard: float | None = None
    medical_scope: str | None = None
    medical_surplus: str | None = None
    charity: str | None = None
    spending_fraction: float | ConsumptionPolicy | None = None
    donation_funding: str | None = None
    candidate = None

    def check(self):
        choices = {
            "wealth_basis": (
                "assets",
                "net",
                "net_wealth",
                "gross_assets",
                "fixed_assets",
            ),
            "tax_schedule": ("no_redistribution", "five_bracket"),
        }
        required = ["debt_half_width", "spending_fraction"]
        if self.tax_schedule != "no_redistribution":
            required += ["thresholds", "medical_standard"]
            choices.update({
                "tax_base": ("primary_income",),
                "deduction": ("same_year_no_carry",),
                "medical_scope": ("low",),
                "medical_surplus": ("carry", "redistribute_low"),
                "charity": ("reserve", "cash_equal_low"),
                "donation_funding": ("liquid_before_deduction",),
            })
        if self.candidate is not None:
            self.candidate.check(self)
            choices["tax_base"] += ("labor_capital", "labor_only")
        missing = [key for key in [*required, *choices] if getattr(self, key) is None]
        if missing:
            raise ValueError("待配置: " + ", ".join(missing))
        for name, allowed in choices.items():
            if getattr(self, name) not in allowed:
                raise ValueError(f"unsupported rule: {name}")
        normalise_spending_fraction(self.spending_fraction)
        if not 0 <= self.debt_half_width < 0.30:
            raise ValueError("invalid spending fraction or debt band")
        if self.medical_standard is not None and (
                not isfinite(self.medical_standard) or self.medical_standard < 0):
            raise ValueError("medical standard must be finite and non-negative")
        if self.tax_schedule == "five_bracket":
            five_bracket_tax(0, self.thresholds)


@dataclass(frozen=True)
class CandidateRules(Rules):
    candidate: Candidate = field(kw_only=True)

    def __post_init__(self):
        if not isinstance(self.candidate, Candidate):
            raise ValueError("候选规则须显式配置")


@dataclass(frozen=True)
class Scenario:
    years: int
    rules: Rules
    rates: tuple
    intensity: float
    # donation_amount(期初家庭, t) 返回本户基准金额（元），t 从 0 起，对应 year=t+1
    donation_amount: Callable[[HouseholdAgent, int], float]
    # 可选动态税档门槛：{年末快照年份: 4 个阈值} 或 ((年份, 阈值), ...)，必须覆盖 1..years。
    # 未提供时沿用 rules.thresholds；固定门槛与等值序列必须得到相同结果。
    tax_threshold_schedule: Mapping | tuple | None = None


@dataclass(frozen=True, slots=True)
class HouseholdYear:
    household: HouseholdAgent  # 年末家庭快照，household.savings 为年末储蓄
    wealth: float
    income: float
    tax: float
    donation: float
    medical: float
    charity: float
    consumption: float


@dataclass(frozen=True, slots=True)
class CandidateYear(HouseholdYear):
    property_income: float
    pre_base: float
    capital_tax: float
    tax_saving: float
    target: float
    drawdown: float
    savings_change: float
    opening_savings: float


@dataclass(frozen=True)
class AnnualResult:
    year: int  # 年末快照，1 到 years
    households: tuple[HouseholdYear, ...]
    accounts: Accounts
    balance_error: float
    donor_bases: tuple = field(default=(), compare=False, repr=False)
    applied_rules: tuple | None = field(default=None, compare=False, repr=False)
    opening_sample: tuple = field(default=(), compare=False, repr=False)
    opening_accounts: Accounts | None = field(default=None, compare=False, repr=False)

    @property
    def weighted_population(self):
        return fsum(r.household.weight * r.household.people for r in self.households)


def _resolve_tax_schedule(scenario):
    schedule = scenario.tax_threshold_schedule
    config = scenario.rules.candidate
    if config and config.tax_growth is not None:
        if schedule is not None:
            raise ValueError("不能同时提交税档序列与年率")
        return {
            t + 1: tuple(
                x * (1 + config.tax_growth) ** t for x in scenario.rules.thresholds
            )
            for t in range(scenario.years)
        }
    if schedule is None:
        return None
    return normalise_tax_schedule(schedule, scenario.years, validate_tax_thresholds)


def tax_thresholds_for(scenario, year: int) -> tuple:
    """返回年末快照年份 ``year`` 实际使用的税档门槛（固定配置或动态序列）。"""
    schedule = getattr(scenario, "tax_threshold_schedule", None)
    if schedule is None:
        c = scenario.rules.candidate
        if c and c.tax_growth is not None:
            return tuple(
                x * (1 + c.tax_growth) ** (year - 1) for x in scenario.rules.thresholds
            )
        return scenario.rules.thresholds
    if type(year) is not int or not 1 <= year <= scenario.years:
        raise ValueError("tax thresholds requested for invalid year")
    resolved = _resolve_tax_schedule(scenario)
    if year not in resolved:
        raise ValueError("missing tax thresholds for year " + str(year))
    return resolved[year]


def _validate(scenario):
    rules = scenario.rules
    rules.check()
    if type(scenario.years) is not int or not 0 <= scenario.years <= 50:
        raise ValueError("years must be an integer from 0 to 50")
    if rules.tax_schedule == "no_redistribution":
        if tuple(scenario.rates) != (0,) * 5 or scenario.intensity != 0:
            raise ValueError("no-redistribution path requires zero rates and intensity")
    else:
        five_bracket_tax(0, rules.thresholds, scenario.rates)
    c = rules.candidate
    if (getattr(scenario.donation_amount, "policy_id", None) == "taxable_base") != bool(
        c and c.donation_base_rate is not None
    ):
        raise ValueError("动态基准率与捐赠策略不匹配")
    if c:
        if (
            c.exemption_schedule is not None
            and len(c.exemption_schedule) != scenario.years
        ):
            raise ValueError("免征序列须完整覆盖年份")
        try:
            if c.tax_growth is not None and scenario.years:
                validate_tax_thresholds(
                    tax_thresholds_for(scenario, scenario.years), "tax_growth"
                )
            invalid = any(not isfinite(c.allowance(t)) for t in range(scenario.years))
        except OverflowError as error:
            raise ValueError("指数化结果溢出") from error
        if invalid:
            raise ValueError("免征额超出范围")
    if scenario.tax_threshold_schedule is not None or (c and c.tax_growth is not None):
        if rules.tax_schedule != "five_bracket":
            raise ValueError(
                "tax_threshold_schedule is only valid with five_bracket tax schedule"
            )
        resolved = _resolve_tax_schedule(scenario)
        for year in range(1, scenario.years + 1):
            five_bracket_tax(0, resolved[year], scenario.rates)
    if (
        not isfinite(scenario.intensity)
        or scenario.intensity < 0
        or not callable(scenario.donation_amount)
    ):
        raise ValueError("invalid donation configuration")


def simulate(households, accounts, scenario):
    return _policy_path(tuple(households), accounts, scenario, scenario, 0)


def _audit_flows(rows, opening, closing, scenario, thresholds=None):
    """从账户净变动和受益户实收反推两种入账，另按扣除差额复核逐户税款。

    ``thresholds`` 为该年末快照年份实际使用的税档门槛；未传时沿用 ``rules.thresholds``。
    """
    rules = scenario.rules
    effective_thresholds = rules.thresholds if thresholds is None else thresholds
    active = rules.tax_schedule == "five_bracket"
    if active:
        # Independent marginal slices. Check the reference at all knots before use.
        a, b, c, d = reference.validate_thresholds(effective_thresholds)
        r, u, v, w, z = reference.validate_rates(scenario.rates)

        def audit_tax(x):
            # 分段独立复核，避免每户反复计算五个 min/max。
            total=r*(x if x<=a else a)
            if x<=a:return total
            total+=u*((x if x<=b else b)-a)
            if x<=b:return total
            total+=v*((x if x<=c else c)-b)
            if x<=c:return total
            total+=w*((x if x<=d else d)-c)
            return total if x<=d else total+z*(x-d)

        for knot in (a, b, c, d, d + 1):
            if audit_tax(knot) != reference.tax(
                knot, scenario.rates, effective_thresholds
            ):
                raise ArithmeticError("tax table mismatch")
    for row in rows:
        expected = 0.0
        if rules.candidate:
            base = max(0, row.pre_base - row.donation) if row.donation else row.pre_base
            expected = (
                audit_tax(base) + rules.candidate.capital_tax_rate * row.property_income
            )
        elif active:
            expected = audit_tax(row.income)
            if row.donation:
                saving = expected - audit_tax(max(0, row.income - row.donation))
                expected -= saving
        if not isclose(row.tax, expected, rel_tol=1e-12, abs_tol=1e-8):
            raise ArithmeticError("household tax mismatch")

    revenue = fsum((closing.government, -opening.government, closing.medical,
                    -opening.medical, fsum(r.household.weight * r.medical for r in rows)))
    donations = fsum((closing.charity, -opening.charity,
                      fsum(r.household.weight * r.charity for r in rows)))
    paid = fsum(r.household.weight * r.tax for r in rows)
    gifts = fsum(r.household.weight * r.donation for r in rows)
    if not isclose(paid, revenue, rel_tol=1e-12, abs_tol=1e-6):
        raise ArithmeticError("weighted tax mismatch")
    if not isclose(gifts, donations, rel_tol=1e-12, abs_tol=1e-6):
        raise ArithmeticError("weighted donation mismatch")


def _annual_tax(thresholds, rates):
    bounds = reference.validate_thresholds(thresholds)
    rates = reference.validate_rates(rates)
    offsets = (0.,) + tuple(five_bracket_tax(x, bounds, rates) for x in bounds)
    lower = (0.,) + bounds

    def tax(x):
        if not isfinite(x) or x < 0:
            raise ValueError("invalid income")
        i = bisect_left(bounds, x)
        return offsets[i] + rates[i] * (x - lower[i])
    return tax


cancel_event = ContextVar("cancel_event",default=None)


def check_cancelled():
    flag=cancel_event.get()
    if flag is not None and flag.is_set():
        raise TimeoutError("请求已取消")


def bulk_eligible(sample,scenario):
    from .experiment_store import DonationPolicy
    return len(sample)>=100 and scenario.rules.tax_schedule=="five_bracket" and type(scenario.donation_amount) is DonationPolicy and all(type(h) is HouseholdAgent for h in sample)


def _policy_path(current, accounts, baseline, policy, intervention_year, prefix=(), stop=None, *, packed=False, support=None):
    _validate(baseline)
    if policy is not baseline:
        _validate(policy)
    rules = baseline.rules
    if not current or len({h.id for h in current}) != len(current):
        raise ValueError("provide nonempty sample with unique household ids")
    debts = {h.id: initial_debt(h.group, h.fixed_assets, epsilon=h.epsilon,
                                half_width=rules.debt_half_width) for h in current}
    baseline_schedule = _resolve_tax_schedule(baseline)
    policy_schedule = (
        baseline_schedule if policy is baseline else _resolve_tax_schedule(policy)
    )
    if bulk_eligible(current,baseline) and bulk_eligible(current,policy):
        from .vector import run
        return run(current,accounts,baseline,policy,intervention_year,prefix,baseline.years if stop is None else stop,
                   debts,(baseline_schedule,policy_schedule),packed, support=support)
    if support is not None:
        raise ValueError("候选低保仅支持批量预设")
    results = list(prefix)
    if prefix:
        accounts = prefix[-1].accounts
        current = tuple(row.household for row in prefix[-1].households)
    recipients = fsum(h.weight for h in current if h.group == "low")
    # 资格、权重与分组消费率在一段政策内固定；切换时重新取规则。
    previous_rules = previous_table = None
    for t in range(len(prefix), baseline.years if stop is None else stop):
        check_cancelled()
        year = t + 1
        uses_policy = t >= intervention_year
        scenario = policy if uses_policy else baseline
        rules = scenario.rules
        schedule = policy_schedule if uses_policy else baseline_schedule
        thresholds = rules.thresholds if schedule is None else schedule[year]
        active = rules.tax_schedule == "five_bracket"
        table = (thresholds, scenario.rates)
        if active and previous_table != table:
            tax_due = _annual_tax(thresholds, scenario.rates)
            previous_table = table
        if rules is not previous_rules:
            fractions = {g: consumption_fraction(rules, g) for g in reference.GROUPS}
            previous_rules = rules
        growth = 1.05**t
        c = rules.candidate
        if c:
            allowance = c.allowance(t)
            merged = rules.tax_base == "primary_income"
            reserve = c.minimum_consumption if c.priority == "basic_first" else 0
            income_only = reserve and not c.allow_savings_drawdown
            base_rate = c.donation_base_rate
        flows = []
        donor_bases = []
        for h in current:
            if c:
                prop = property_income(
                    h.savings, h.fixed_assets, debts[h.id], rules.wealth_basis
                )
                labor = h.labor0 * growth
                income = labor + prop
                pre = (
                    income
                    if merged
                    else (labor - allowance if labor > allowance else 0.0)
                )
                capital = c.capital_tax_rate * prop
                saving = 0.0
                gift = 0.0
                if h.group == "high":
                    before = tax_due(pre)
                    amount = (
                        scenario.donation_amount(h, t)
                        if base_rate is None
                        else pre * base_rate
                    )
                    desired = scenario.intensity * amount
                    if not isfinite(amount) or amount < 0 or not isfinite(desired):
                        raise ValueError("非法捐赠")
                    donor_bases.append((h.id, amount))
                    # 禁止补消费且须预留基本需求时，仅用当期剩余收入捐赠。
                    liquid_for_gift = 0 if income_only else h.savings
                    gift = min(
                        desired,
                        max(0, liquid_for_gift + income - before - capital - reserve),
                    )
                    after = tax_due(max(0, pre - gift))
                    saving = before - after
                else:
                    after = tax_due(pre)
                flows.append(
                    (h, income, after + capital, gift, prop, pre, capital, saving)
                )
                continue
            income = h.labor0 * growth + property_income(
                h.savings, h.fixed_assets, debts[h.id], rules.wealth_basis
            )
            if not active:
                flows.append((h, income, 0.0, 0.0))
                continue
            gift = 0.0
            if h.group == "high":
                before = tax_due(income)
                amount = scenario.donation_amount(h, t)
                if not isfinite(amount) or amount < 0:
                    raise ValueError("invalid base donation")
                donor_bases.append((h.id, amount))
                gift = min(scenario.intensity * amount, h.savings + income - before)
            paid = tax_due(max(0, income - gift) if gift else income)
            flows.append((h, income, paid, gift))
        revenue = fsum(flow[0].weight * flow[2] for flow in flows)
        pool = accounts.charity + fsum(flow[0].weight * flow[3] for flow in flows)
        budget = accounts.medical + 0.10 * revenue
        medical_total = charity_total = 0.0
        if active and recipients:
            if rules.medical_scope == "low":
                medical_total = min(budget, rules.medical_standard * recipients)
                if rules.medical_surplus == "redistribute_low":
                    medical_total = budget
            if rules.charity == "cash_equal_low":
                charity_total = pool
        closing = Accounts(
            budget - medical_total,
            accounts.government + 0.90 * revenue,
            pool - charity_total,
        )
        rows = []
        per_medical = medical_total / recipients if recipients else 0
        per_charity = charity_total / recipients if recipients else 0
        for flow in flows:
            if c:
                h, income, paid, gift, prop, pre, capital, saving = flow
            else:
                h, income, paid, gift = flow
            medical = per_medical if h.group == "low" else 0
            charity = per_charity if h.group == "low" else 0
            resources = income - paid - gift + medical + charity
            if c:
                target, consumption, draw = consume(
                    resources, h.savings, fractions[h.group], c
                )
            else:
                consumption = fractions[h.group] * max(0, resources)
            liquid = fsum((h.savings, resources, -consumption))
            if -1e-9 < liquid < 0:
                liquid = 0.0
            end = HouseholdAgent(
                h.id,
                h.group,
                h.people,
                h.weight,
                h.labor0,
                liquid,
                h.fixed_assets,
                h.epsilon,
            )
            wealth = end.savings + end.fixed_assets - debts[h.id]
            if c:
                rows.append(
                    CandidateYear(
                        end,
                        wealth,
                        income,
                        paid,
                        gift,
                        medical,
                        charity,
                        consumption,
                        prop,
                        pre,
                        capital,
                        saving,
                        target,
                        draw,
                        liquid - h.savings,
                        h.savings,
                    )
                )
                continue
            rows.append(HouseholdYear(end, wealth, income, paid, gift, medical, charity, consumption))
        _audit_flows(rows, accounts, closing, scenario, thresholds)
        change = fsum(h.weight * (row.household.savings - h.savings)
                      for h, row in zip(current, rows)) + closing.total - accounts.total
        expected = fsum(row.household.weight * (row.income - row.consumption) for row in rows)
        if not isclose(change, expected, rel_tol=1e-12, abs_tol=1e-6):
            raise ArithmeticError("annual cash ledger does not balance")
        results.append(AnnualResult(t + 1, tuple(rows), closing, change - expected,
                                    tuple(donor_bases),
                                    (rules,tuple(scenario.rates),scenario.intensity,tuple(thresholds or ())),
                                    tuple(current) if not t else (), accounts if not t else None))
        accounts, current = closing, tuple(row.household for row in rows)
    return tuple(results)


def validate_scenario(scenario):
    """校验情景配置（规则、年份、税档与税率等）；非法配置直接抛 ValueError。"""
    _validate(scenario)


def _check_shared_inputs(households, accounts, baseline, policy, intervention_year):
    baseline.rules.check()
    if baseline.rules.tax_schedule != "five_bracket":
        raise ValueError("baseline requires five_bracket")
    if baseline.rules.medical_standard != 1500:
        raise ValueError("baseline medical_standard must be 1500")
    sample = tuple(households)
    if baseline.years != policy.years or not 0 <= intervention_year <= baseline.years:
        raise ValueError("incompatible horizons")
    if type(intervention_year) is not int:
        raise ValueError("intervention_year must be an integer")
    if baseline.rules.debt_half_width != policy.rules.debt_half_width:
        raise ValueError("initial debt configuration must match")
    return sample


def policy_path(households, accounts, baseline, policy, *, intervention_year):
    """只运行政策干预情景的年度结果路径（生效前按基准规则逐项重放）。"""
    sample = _check_shared_inputs(
        households, accounts, baseline, policy, intervention_year)
    return _policy_path(sample, accounts, baseline, policy, intervention_year)


def compare(households, accounts, baseline, policy, *, intervention_year):
    """零起始政策生效年。政策分支使用相同初值，生效前使用基准配置。"""
    sample = _check_shared_inputs(
        households, accounts, baseline, policy, intervention_year)
    base = simulate(sample, accounts, baseline)
    alternative = _policy_path(sample, accounts, baseline, policy, intervention_year,
                               base[:intervention_year])
    return base, alternative
