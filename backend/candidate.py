"""候选行为配置与可独立选择的收益基数。"""

from dataclasses import dataclass
from math import isfinite
from typing import Literal


@dataclass(frozen=True, slots=True)
class Candidate:
    exemption: float
    exemption_unit: Literal["household_year"]
    exemption_growth: float
    capital_tax_rate: float
    minimum_consumption: float
    allow_savings_drawdown: bool
    priority: Literal["basic_first", "donation_first"]
    deduction_basis: Literal["labor", "primary_income"]
    tax_growth: float | None = None
    donation_base_rate: float | None = None
    exemption_schedule: tuple[float, ...] | None = None

    def __post_init__(self):
        if self.deduction_basis not in ("labor", "primary_income"):
            raise ValueError("捐赠扣除对象须为劳动或合并税基")
        if self.exemption_schedule is not None:
            if not isinstance(self.exemption_schedule, (tuple, list)):
                raise ValueError("免征额序列须为逐年列表")
            object.__setattr__(
                self, "exemption_schedule", tuple(self.exemption_schedule)
            )
        for x in (
            self.exemption,
            self.minimum_consumption,
            self.capital_tax_rate,
            *(self.exemption_schedule or ()),
        ):
            if type(x) not in (float, int) or not isfinite(x) or x < 0:
                raise ValueError("金额和税率须为非负有限数")
        if self.capital_tax_rate > 1 or type(self.allow_savings_drawdown) is not bool:
            raise ValueError("资本税率或动用储蓄开关非法")
        if (
            self.priority not in ("basic_first", "donation_first")
            or self.exemption_unit != "household_year"
        ):
            raise ValueError("未实现该优先级或免征单位")
        for x in (self.tax_growth, self.exemption_growth):
            if x is not None and (
                type(x) not in (int, float) or not isfinite(x) or x <= -1
            ):
                raise ValueError("指数化年率必须大于-1")
        if self.exemption_growth is None:
            raise ValueError("免征额年率 exemption_growth 必填，固定免征额请填 0")
        if self.exemption_schedule is not None and self.exemption_growth:
            raise ValueError("免征额序列与年率不能同时生效")
        x = self.donation_base_rate
        if x is not None and (type(x) not in (int, float) or not 0 <= x <= 1):
            raise ValueError("非法捐赠基准率")

    def check(self, rules):
        if rules.tax_schedule != "five_bracket":
            raise ValueError("候选机制仅适用于五档税制")
        if rules.tax_base == "primary_income":
            if (
                self.deduction_basis != "primary_income"
                or self.exemption
                or self.exemption_growth
                or self.exemption_schedule is not None
            ):
                raise ValueError("旧税基不使用劳动免征额")
        elif self.deduction_basis != "labor":
            raise ValueError("分税模式仅允许扣除劳动税基")
        if rules.tax_base != "labor_capital" and self.capital_tax_rate:
            raise ValueError("仅分列比例税模式可设置非零资本税率")

    def allowance(self, t):
        if self.exemption_schedule is not None:
            return self.exemption_schedule[t]
        return self.exemption * (1 + self.exemption_growth) ** t


def property_income(savings, fixed, debt, basis):
    if basis == "net_wealth":
        return 0.02 * max(savings + fixed - debt, 0)
    if basis == "net":
        return 0.02 * (savings + fixed - debt)
    if basis in ("assets", "gross_assets"):
        return 0.02 * (savings + fixed)
    if basis == "fixed_assets":
        return 0.02 * fixed
    raise ValueError("未知收益计提口径")


def consume(resources, opening, fraction, config):
    positive = resources if resources > 0 else 0
    target = fraction * positive
    if target < config.minimum_consumption:
        target = config.minimum_consumption
    cash = opening + resources
    if cash < -1e-9:
        raise ArithmeticError("结算后现金不足")
    limit = cash if config.allow_savings_drawdown and cash > 0 else positive
    actual = target if target <= limit else limit
    return target, actual, actual - positive if actual > positive else 0
