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
    intensity: Money | None = None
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
    exemption: Money
    exemption_unit: Literal["household_year"]
    exemption_growth: Annotated[float, Field(gt=-1)]
    capital_tax_rate: Annotated[float, Field(ge=0, le=1)]
    minimum_consumption: Money
    allow_savings_drawdown: bool
    priority: Literal["basic_first", "donation_first"]
    deduction_basis: Literal["labor", "primary_income"]
    tax_growth: Annotated[float, Field(gt=-1)] | None = None
    donation_base_rate: Annotated[float, Field(ge=0, le=1)] | None = None
    exemption_schedule: list[Money] | None = None


class Settings(Changes):
    candidate: Options | None = None
    rates: Five
    intensity: Money
    wealth_basis: Literal["assets", "net", "net_wealth", "gross_assets", "fixed_assets"]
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
            data["candidate"] = Candidate(**config)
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
