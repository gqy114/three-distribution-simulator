"""显式配置的现金转移情景接口。金额以元计，权重为代表户数。"""
from dataclasses import dataclass, fields, replace
from collections.abc import Callable
from math import fsum, isclose, isfinite

from reference.model import validate_group
from .formulas import five_bracket_tax, initial_debt


@dataclass(frozen=True)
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
        validate_group(self.group)
        if not self.id or type(self.people) is not int or self.people < 1:
            raise ValueError("invalid household identity or population")
        if not isfinite(self.weight) or self.weight <= 0:
            raise ValueError("invalid household weight")
        if any(not isfinite(v) or v < 0 for v in (self.labor0, self.savings, self.fixed_assets)):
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
    medical: str | None = None
    charity: str | None = None
    spending_fraction: float | None = None
    eligibility: str | None = None
    donation_funding: str | None = None
    stock_update: str | None = None

    def check(self):
        missing = [f.name for f in fields(self) if getattr(self, f.name) is None]
        if missing:
            raise ValueError("待配置: " + ", ".join(missing))
        choices = {
            "wealth_basis": ("assets", "net"),
            "tax_base": ("primary_income",),
            "deduction": ("same_year_no_carry",),
            "medical": ("cash_equal_carry",),
            "charity": ("reserve", "cash_equal_low"),
            "eligibility": ("fixed_initial_groups",),
            "donation_funding": ("liquid_before_deduction",),
            "stock_update": ("liquid_only_fixed_debt",),
        }
        for name, allowed in choices.items():
            if getattr(self, name) not in allowed:
                raise ValueError(f"unsupported rule: {name}")
        if not 0 <= self.spending_fraction <= 1 or not 0 <= self.debt_half_width < 0.30:
            raise ValueError("invalid spending fraction or debt band")
        five_bracket_tax(0, self.thresholds)


@dataclass(frozen=True)
class Scenario:
    years: int
    rules: Rules
    rates: tuple
    intensity: float
    # 每户每年度基准捐赠额，由调用方明确提供
    donation_amount: Callable[[HouseholdAgent, int], float]


@dataclass(frozen=True)
class HouseholdYear:
    household: HouseholdAgent  # 年末储蓄余额
    wealth: float
    income: float
    tax: float
    donation: float
    medical: float
    charity: float
    consumption: float


@dataclass(frozen=True)
class AnnualResult:
    year: int  # 年末快照，1 到 years
    households: tuple[HouseholdYear, ...]
    accounts: Accounts
    balance_error: float


def _validate(scenario):
    rules = scenario.rules
    rules.check()
    five_bracket_tax(0, rules.thresholds, scenario.rates)
    if type(scenario.years) is not int or not 0 <= scenario.years <= 50:
        raise ValueError("years must be an integer from 0 to 50")
    if not isfinite(scenario.intensity) or scenario.intensity < 0 or not callable(scenario.donation_amount):
        raise ValueError("invalid donation configuration")


def simulate(households, accounts, scenario):
    return _policy_path(tuple(households), accounts, scenario, scenario, 0)


def _policy_path(current, accounts, baseline, policy, intervention_year):
    _validate(baseline)
    _validate(policy)
    rules = baseline.rules
    if not current or len({h.id for h in current}) != len(current):
        raise ValueError("provide nonempty sample with unique household ids")
    debts = {h.id: initial_debt(h.group, h.fixed_assets, epsilon=h.epsilon,
                                half_width=rules.debt_half_width) for h in current}
    results = []
    for t in range(baseline.years):
        scenario = baseline if t < intervention_year else policy
        rules = scenario.rules
        flows = []
        for h in current:
            assets = h.savings + h.fixed_assets
            basis = assets if rules.wealth_basis == "assets" else assets - debts[h.id]
            income = h.labor0 * 1.05 ** t + 0.02 * basis
            before = five_bracket_tax(income, rules.thresholds, scenario.rates)
            gift = 0.0
            if h.group == "high":
                amount = scenario.donation_amount(h, t)
                if not isfinite(amount) or amount < 0:
                    raise ValueError("invalid base donation")
                gift = min(scenario.intensity * amount, h.savings + income - before)
            paid = five_bracket_tax(max(0, income - gift), rules.thresholds, scenario.rates)
            flows.append((h, income, paid, gift))
        revenue = fsum(h.weight * tax for h, _, tax, _ in flows)
        pool = accounts.charity + fsum(h.weight * d for h, _, _, d in flows)
        budget = accounts.medical + 0.10 * revenue
        recipients = fsum(h.weight for h in current if h.group == "low")
        medical_total = min(budget, 1500 * recipients)
        charity_total = pool if recipients and rules.charity == "cash_equal_low" else 0
        closing = Accounts(budget - medical_total, accounts.government + 0.90 * revenue,
                           pool - charity_total)
        rows = []
        for h, income, paid, gift in flows:
            medical = medical_total / recipients if h.group == "low" else 0
            charity = charity_total / recipients if h.group == "low" else 0
            resources = income - paid - gift + medical + charity
            consumption = rules.spending_fraction * max(0, resources)
            liquid = fsum((h.savings, resources, -consumption))
            if -1e-9 < liquid < 0:
                liquid = 0.0
            end = replace(h, savings=liquid)
            wealth = end.savings + end.fixed_assets - debts[h.id]
            rows.append(HouseholdYear(end, wealth, income, paid, gift, medical, charity, consumption))
        change = fsum(h.weight * (row.household.savings - h.savings)
                      for h, row in zip(current, rows)) + closing.total - accounts.total
        expected = fsum(row.household.weight * (row.income - row.consumption) for row in rows)
        if not isclose(change, expected, rel_tol=1e-12, abs_tol=1e-6):
            raise ArithmeticError("annual cash ledger does not balance")
        results.append(AnnualResult(t + 1, tuple(rows), closing, change - expected))
        accounts, current = closing, tuple(row.household for row in rows)
    return tuple(results)


def compare(households, accounts, baseline, policy, *, intervention_year):
    """零起始政策生效年。政策分支使用相同初值，生效前使用基准配置。"""
    sample = tuple(households)
    if baseline.years != policy.years or not 0 <= intervention_year <= baseline.years:
        raise ValueError("incompatible horizons")
    if type(intervention_year) is not int:
        raise ValueError("intervention_year must be an integer")
    if baseline.rules.debt_half_width != policy.rules.debt_half_width:
        raise ValueError("initial debt configuration must match")
    base = simulate(sample, accounts, baseline)
    # 从相同初值重放，按年度切换政策，始终保留绝对年份。
    alternative = _policy_path(sample, accounts, baseline, policy, intervention_year)
    return base, alternative
