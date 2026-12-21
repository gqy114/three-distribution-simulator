"""HTTP input boundary. Economic values are supplied by the caller."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from .candidate import Candidate
from .consumption import ConsumptionPolicy
from .grouping import GroupingConfig
from .simulation import (
    Accounts,
    CandidateRules,
    HouseholdAgent,
    Rules,
    Scenario,
    validate_scenario,
)

INTENSITY_HELP = "无量纲倍数，1 为基准，50 表示50倍。课堂建议0至2倍，步长0.1。"
Money = Annotated[float, Field(ge=0)]
Year = Annotated[int, Field(ge=0, le=50)]
Name = Annotated[str, Field(min_length=1, max_length=80, pattern=r"\S")]
Four = Annotated[list[Money], Field(min_length=4, max_length=4)]
Five = Annotated[list[Money], Field(min_length=5, max_length=5)]


class Input(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False)


class Household(Input):
    id: Name
    group: Literal["low", "lower_mid", "mid", "upper_mid", "high"]
    people: Annotated[int, Field(gt=0)]
    weight: Annotated[float, Field(gt=0)]
    labor0: Money
    savings: Money
    fixed_assets: Money
    epsilon: float


class Opening(Input):
    medical: Money
    government: Money
    charity: Money


class Groups(Input):
    mode: Literal["fixed_initial", "fixed_threshold", "weighted_quantile"]
    income_measure: Literal["annual_income"]
    update_timing: Literal["each_snapshot", "initial_only"]
    thresholds: Four | None = None
    threshold_schedule: list[Four] | None = None
    target_shares: Five | None = None
    quantile_weight: Literal["household", "population"] | None = None
    tie_method: Literal["lower", "upper"] | None = None

    def domain(self):
        data = self.model_dump()
        if self.threshold_schedule is not None:
            data["threshold_schedule"] = dict(enumerate(self.threshold_schedule))
        config = GroupingConfig(**data)
        config.check()
        return config


class Secondary(Input):
    rates: Five | None = None
    thresholds: Four | None = None
    tax_threshold_schedule: list[Four] | None = None
    medical_standard: Money | None = None
    medical_surplus: Literal["carry", "redistribute_low"] | None = None

    def domain(self):
        return Changes(**self.model_dump(exclude_unset=True)).domain()


class Third(Input):
    intensity: Money | None = Field(None, description=INTENSITY_HELP)
    charity: Literal["reserve", "cash_equal_low"] | None = None

    def domain(self):
        return Changes(**self.model_dump(exclude_unset=True)).domain()


class Changes(Secondary, Third):
    def domain(self):
        data = self.model_dump(exclude_unset=True)
        if None in data.values():
            raise ValueError("请省略不调整的字段，不能传空值")
        for key in ("rates", "thresholds"):
            if key in data:
                data[key] = tuple(data[key])
        if isinstance(data.get("spending_fraction"), dict):
            data["spending_fraction"] = ConsumptionPolicy(
                "group_fraction", fractions=self.spending_fraction
            )
        if self.tax_threshold_schedule is not None:
            data["tax_threshold_schedule"] = dict(
                enumerate(self.tax_threshold_schedule, 1)
            )
        return data


class Options(Input):
    """仅显式启用的机制需要参数。省略消费下限整组表示沿用比例消费。"""

    exemption: Money | None = Field(None, description="劳动分税必填，年度金额，元")
    exemption_unit: Literal["household_year"] | None = Field(
        None, description="劳动分税必填"
    )
    exemption_indexed: bool | None = Field(
        None, description="为 true 时须提供 exemption_growth"
    )
    exemption_growth: Annotated[float, Field(gt=-1)] | None = Field(
        None, description="省略且未开启指数化表示固定免征额"
    )
    capital_tax_rate: Annotated[float, Field(ge=0, le=1)] | None = Field(
        None, description="labor_capital 必填，比例"
    )
    minimum_consumption: Money | None = Field(
        None, description="与储蓄开关及支付顺序成组填写"
    )
    allow_savings_drawdown: bool | None = None
    priority: Literal["basic_first", "donation_first"] | None = None
    deduction_basis: Literal["labor", "primary_income"] | None = Field(
        None, description="分税时须明确 labor"
    )
    tax_growth: Annotated[float, Field(gt=-1)] | None = Field(
        None, description="税档年率，与年度税档序列互斥"
    )
    donation_base_rate: Annotated[float, Field(ge=0, le=1)] | None = Field(
        None, description="与 donation_yuan 二选一"
    )
    exemption_schedule: list[Money] | None = None

    def resolve(self, tax_base):
        from .errors import Invalid

        def reject(key, message, code="INVALID_CANDIDATE"):
            raise Invalid(code, "baseline.candidate." + key, message)

        data = self.model_dump(exclude_unset=True)
        for k, v in data.items():
            if v is None:
                reject(k, "请提供有效数值或省略未启用的参数，不能传空值。")
        if not data:
            reject("", "请指定候选机制或省略 candidate。")

        def require(*keys):
            for key in keys:
                if key not in data:
                    reject(key, "当前机制已启用，此参数必填。", "MISSING_PARAMETER")

        if tax_base in ("labor_only", "labor_capital"):
            require("exemption", "exemption_unit", "deduction_basis")
        if tax_base == "labor_capital":
            require("capital_tax_rate")
        indexed = data.pop("exemption_indexed", None)
        if indexed:
            require("exemption_growth")
            if "exemption_schedule" in data:
                reject("exemption_schedule", "免征额序列不能与年率指数化同时启用。")
        if indexed is False and data.get("exemption_growth"):
            reject("exemption_growth", "关闭指数化时不能填写非零年率。")
        floor = ("minimum_consumption", "allow_savings_drawdown", "priority")
        if any(k in data for k in floor):
            require(*floor)
        # 中性值只用于未启用的操作，不写回请求、参数默认值或模板。
        neutral = {
            "exemption": 0,
            "exemption_unit": "household_year",
            "exemption_growth": 0,
            "capital_tax_rate": 0,
            "minimum_consumption": 0,
            "allow_savings_drawdown": False,
            "priority": "donation_first",
            "deduction_basis": "primary_income",
        }
        return Candidate(**(neutral | data))


class Settings(Changes):
    candidate: Options | None = None
    rates: Five
    intensity: Money = Field(description=INTENSITY_HELP)
    wealth_basis: Literal[
        "assets", "net", "net_wealth", "gross_assets", "fixed_assets"
    ] = Field(
        description="独立选择。net 保留符号，net_wealth 负值按零计提，gross_assets 或 assets 为总资产，fixed_assets 为固定资产"
    )
    spending_fraction: Money | dict[str, Money]
    debt_half_width: Annotated[float, Field(ge=0, lt=0.30)]
    tax_schedule: Literal["five_bracket", "no_redistribution"]
    tax_base: Literal["primary_income", "labor_capital", "labor_only"] | None = None
    deduction: Literal["same_year_no_carry"] | None = None
    medical_scope: Literal["low"] | None = None
    donation_funding: Literal["liquid_before_deduction"] | None = None
    donation_yuan: Money | dict[str, list[Money]] | None = None

    def scenario(self, years, sample):
        data = self.domain()
        if self.tax_schedule == "no_redistribution" and any(
            k in data
            for k in (
                "medical_standard",
                "thresholds",
                "medical_scope",
                "medical_surplus",
                "tax_base",
                "deduction",
                "charity",
                "donation_funding",
            )
        ):
            raise ValueError("独立敏感性实验不接受税档和转移配置")
        config = data.pop("candidate", None)
        if config is not None:
            data["candidate"] = self.candidate.resolve(self.tax_base)
        dynamic = (
            self.candidate is not None and self.candidate.donation_base_rate is not None
        )
        values = data.pop("donation_yuan", None)
        if dynamic == (values is not None):
            raise ValueError("逐户金额与动态基准率必须二选一")
        if isinstance(values, dict):
            ids = {h.id for h in sample if h.group == "high"}
            if set(values) != ids or any(len(v) != years for v in values.values()):
                raise ValueError("须为每个高收入户提供完整年度捐赠基数")

        def amount(h, t):
            return values[h.id][t] if isinstance(values, dict) else values

        if not isinstance(values, dict):
            from .experiment_store import DonationPolicy

            amount = (
                DonationPolicy("taxable_base", {})
                if dynamic
                else DonationPolicy("constant_amount", {"amount": values})
            )

        rates, intensity = data.pop("rates"), data.pop("intensity")
        schedule = data.pop("tax_threshold_schedule", None)
        scenario = Scenario(
            years,
            (CandidateRules if config is not None else Rules)(**data),
            rates,
            intensity,
            amount,
            schedule,
        )
        validate_scenario(scenario)
        return scenario


class Run(Input):
    years: Year
    households: Annotated[list[Household], Field(min_length=1, max_length=5000)]
    accounts: Opening
    baseline: Settings
    grouping: Groups
    initial_incomes: dict[str, Money] | None = None
    seed: int | None = None
    mode: Literal["ordinary", "professional"] = "ordinary"
    cache: bool = False
    output_level: Literal["summary", "full"] = "full"
    track: Annotated[list[Name], Field(max_length=10)] = Field(default_factory=list)

    def inputs(self):
        sample = tuple(HouseholdAgent(**item.model_dump()) for item in self.households)
        ids = {h.id for h in sample}
        if len(ids) != len(sample) or not set(self.track) <= ids:
            raise ValueError("家庭编号重复或追踪编号不存在")
        return (
            sample,
            Accounts(**self.accounts.model_dump()),
            self.baseline.scenario(self.years, sample),
        )


class Comparison(Run):
    intervention_year: Year
    policy: Changes
    include_replay: bool = False
    template: Literal["tax", "gift", "reset", "joint", "timing"] | None = None


class Experiment(Input):
    id: Name
    changes: Changes
    intervention_year: Year | None = None


class Batch(Run):
    intervention_year: Year
    experiments: Annotated[list[Experiment], Field(min_length=1, max_length=8)]


class Interaction(Run):
    intervention_year: Year
    secondary: Secondary
    third: Third
