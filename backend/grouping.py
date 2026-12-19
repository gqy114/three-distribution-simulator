"""Independent statistical reclassification and household mobility analysis.

``income_measure`` 目前只实现 ``annual_income``：调用方按家庭传入当年初次分配
收入（劳动收入 + 固定资产收益）的年度流量。税前/税后/可支配/等值化等口径尚未
实现，传入时直接拒绝，不做静默回退。分组只改变统计口径，不改变家庭的政策资格。
"""

from dataclasses import dataclass
from math import fsum, isclose, isfinite
from typing import Mapping

from reference.model import GROUPS

from .simulation import AnnualResult, HouseholdAgent
from .thresholds import (
    normalise_income_schedule,
    require_income_years,
    validate_income_thresholds,
)


# 已实现、真正参与计算的收入口径。新增口径必须先有收入定义，再接计算。
INCOME_MEASURES = ("annual_income",)
# 尚未实现的口径，仅用于错误信息，说明为什么被拒绝。
PENDING_INCOME_MEASURES = (
    "before_tax_income",
    "after_tax_income",
    "disposable_income",
    "equivalized_income",
)


@dataclass(frozen=True)
class GroupingConfig:
    mode: str
    income_measure: str
    update_timing: str
    thresholds: tuple[float, ...] | None = None
    target_shares: tuple[float, ...] | None = None
    quantile_weight: str | None = None
    tie_method: str | None = None
    # 可选动态收入阶层阈值：{快照年份: 4 个阈值} 或 ((年份, 阈值), ...)，仅 fixed_threshold
    # 使用，与 thresholds 二选一；缺年/非递增拒绝，不静默延用。
    threshold_schedule: Mapping | tuple | None = None

    def check(self) -> None:
        if self.mode not in ("fixed_initial", "fixed_threshold", "weighted_quantile"):
            raise ValueError("mode must be fixed_initial, fixed_threshold, or weighted_quantile")
        if not isinstance(self.income_measure, str) or not self.income_measure.strip():
            raise ValueError("income_measure must be explicitly configured")
        if self.income_measure not in INCOME_MEASURES:
            raise ValueError(
                "income_measure 未支持: " + self.income_measure
                + "；当前仅实现 " + ", ".join(INCOME_MEASURES)
                + "（家庭年度初次分配收入）。"
                + "待实现的候选口径: " + ", ".join(PENDING_INCOME_MEASURES)
                + "，需先确认家庭收入定义"
            )
        if self.update_timing not in ("each_snapshot", "initial_only"):
            raise ValueError("update_timing must be each_snapshot or initial_only")
        if self.mode == "fixed_threshold":
            if self.thresholds is None and self.threshold_schedule is None:
                raise ValueError("fixed_threshold requires four explicit income thresholds")
            if self.thresholds is not None and self.threshold_schedule is not None:
                raise ValueError(
                    "fixed_threshold requires either thresholds or threshold_schedule")
            if self.thresholds is not None:
                _validate_thresholds(self.thresholds)
            else:
                normalise_income_schedule(
                    self.threshold_schedule, validate_income_thresholds)
            if self.tie_method not in ("lower", "upper"):
                raise ValueError("fixed_threshold requires tie_method lower or upper")
        elif self.thresholds is not None or self.threshold_schedule is not None:
            raise ValueError("thresholds are only valid for fixed_threshold")
        if self.mode == "weighted_quantile":
            _validate_shares(self.target_shares)
            if self.quantile_weight not in ("household", "population"):
                raise ValueError("weighted_quantile requires quantile_weight household or population")
            if self.tie_method not in ("lower", "upper"):
                raise ValueError("weighted_quantile requires tie_method lower or upper")
        elif any(value is not None for value in (self.target_shares, self.quantile_weight)):
            raise ValueError("quantile settings are only valid for weighted_quantile")


def _thresholds_for(config, year: int | None) -> tuple[float, ...] | None:
    """返回某快照年份实际使用的收入阶层阈值：固定配置或动态序列。"""
    if config.mode != "fixed_threshold":
        return None
    if config.threshold_schedule is None:
        return _validate_thresholds(config.thresholds)
    if type(year) is not int or year < 0:
        raise ValueError("threshold_schedule requires a non-negative integer snapshot year")
    schedule = normalise_income_schedule(
        config.threshold_schedule, validate_income_thresholds)
    if year not in schedule:
        raise ValueError("missing income thresholds for year " + str(year))
    return schedule[year]


def _validate_thresholds(thresholds: tuple[float, ...] | None) -> tuple[float, ...]:
    if thresholds is None or len(thresholds) != 4:
        raise ValueError("fixed_threshold requires four explicit income thresholds")
    values = tuple(float(value) for value in thresholds)
    if any(not isfinite(value) for value in values) or any(
        left >= right for left, right in zip(values, values[1:])
    ):
        raise ValueError("income thresholds must be finite and strictly increasing")
    return values


def _validate_shares(shares: tuple[float, ...] | None) -> tuple[float, ...]:
    if shares is None or len(shares) != len(GROUPS):
        raise ValueError("weighted_quantile requires five explicit target shares")
    values = tuple(float(value) for value in shares)
    if any(not isfinite(value) or value <= 0 for value in values):
        raise ValueError("target shares must be finite and positive")
    if not isclose(fsum(values), 1.0, rel_tol=0, abs_tol=1e-9):
        raise ValueError("target shares must sum to 1 without normalization")
    return values


@dataclass(frozen=True)
class HouseholdGrouping:
    household_id: str
    initial_group: str
    current_group: str


@dataclass(frozen=True)
class GroupSnapshot:
    year: int
    households: tuple[HouseholdGrouping, ...]
    target_shares: tuple[float, ...] | None
    actual_shares: tuple[float, ...]
    deviations: tuple[float, ...] | None
    mode: str
    income_measure: str
    update_timing: str
    thresholds: tuple[float, ...] | None
    quantile_weight: str | None
    tie_method: str | None

    @property
    def current_by_id(self) -> dict[str, str]:
        return {row.household_id: row.current_group for row in self.households}

    @property
    def initial_by_id(self) -> dict[str, str]:
        return {row.household_id: row.initial_group for row in self.households}


def assign_groups(
    households: tuple[HouseholdAgent, ...] | list[HouseholdAgent],
    incomes: Mapping[str, float] | None,
    config: GroupingConfig,
    *,
    year: int | None = None,
) -> tuple[
    dict[str, str],
    tuple[float, ...] | None,
    tuple[float, ...],
    tuple[float, ...] | None,
]:
    config.check()
    members = tuple(households)
    ids = [household.id for household in members]
    if len(ids) != len(set(ids)):
        raise ValueError("household ids must be unique")
    if config.mode == "fixed_initial":
        assignments = {household.id: household.group for household in members}
        actual = _actual_shares(members, assignments, "household")
        return assignments, None, actual, None
    if incomes is None or set(incomes) != set(ids):
        raise ValueError("dynamic grouping requires one income per household id")
    if any(not isfinite(value) for value in incomes.values()):
        raise ValueError("grouping incomes must be finite")
    if config.mode == "fixed_threshold":
        thresholds = _thresholds_for(config, year)
        assignments = {}
        for household in members:
            value = incomes[household.id]
            group_index = 0
            for threshold in thresholds:
                if value > threshold or (value == threshold and config.tie_method == "upper"):
                    group_index += 1
                else:
                    break
            assignments[household.id] = GROUPS[group_index]
        return assignments, None, _actual_shares(members, assignments, "household"), None

    shares = _validate_shares(config.target_shares)
    weight_basis = config.quantile_weight
    weighted = [
        (incomes[household.id],
         household.weight * (household.people if weight_basis == "population" else 1),
         household.id)
        for household in members
    ]
    if any(not isfinite(weight) or weight <= 0 for _, weight, _ in weighted):
        raise ValueError("quantile weights must be finite and positive")
    weighted.sort(key=lambda row: (row[0], row[2]))
    total_weight = fsum(weight for _, weight, _ in weighted)
    boundaries = []
    running = 0.0
    for share in shares[:-1]:
        running += share
        boundaries.append(running)

    assignments: dict[str, str] = {}
    cumulative = 0.0
    index = 0
    while index < len(weighted):
        end = index + 1
        while end < len(weighted) and weighted[end][0] == weighted[index][0]:
            end += 1
        block = weighted[index:end]
        block_weight = fsum(row[1] for row in block)
        midpoint = (cumulative + block_weight / 2) / total_weight
        group_index = len(GROUPS) - 1
        for boundary_index, boundary in enumerate(boundaries):
            if midpoint < boundary - 1e-12:
                group_index = boundary_index
                break
            if abs(midpoint - boundary) <= 1e-12:
                group_index = boundary_index if config.tie_method == "lower" else boundary_index + 1
                break
        for _, _, household_id in block:
            assignments[household_id] = GROUPS[group_index]
        cumulative += block_weight
        index = end
    actual = _actual_shares(members, assignments, weight_basis)
    deviations = tuple(actual_share - target for actual_share, target in zip(actual, shares))
    return assignments, shares, actual, deviations


def _actual_shares(
    households: tuple[HouseholdAgent, ...],
    assignments: Mapping[str, str],
    weight_basis: str,
) -> tuple[float, ...]:
    weights = {group: [] for group in GROUPS}
    for household in households:
        weight = household.weight * (
            household.people if weight_basis == "population" else 1
        )
        weights[assignments[household.id]].append(weight)
    total = fsum(value for group_weights in weights.values() for value in group_weights)
    if total == 0:
        return (0.0,) * len(GROUPS)
    return tuple(fsum(weights[group]) / total for group in GROUPS)


def build_group_history(
    initial_households: tuple[HouseholdAgent, ...],
    results: tuple[AnnualResult, ...],
    config: GroupingConfig,
    *,
    initial_incomes: Mapping[str, float] | None = None,
) -> tuple[GroupSnapshot, ...]:
    config.check()
    if config.threshold_schedule is not None:
        schedule = normalise_income_schedule(
            config.threshold_schedule, validate_income_thresholds)
        require_income_years(schedule, len(results))
    initial_ids = {household.id for household in initial_households}
    if not initial_households or len(initial_ids) != len(initial_households):
        raise ValueError("provide a nonempty sample with unique household ids")
    first, first_targets, first_actual, first_deviations = assign_groups(
        initial_households, initial_incomes, config, year=0
    )
    initial_groups = {household.id: household.group for household in initial_households}
    history = [_snapshot(
        0, initial_groups, first, initial_households, first_targets, first_actual,
        first_deviations, config, thresholds=_thresholds_for(config, 0),
    )]
    previous = first
    from dataclasses import replace
    for expected_year, result in enumerate(results, start=1):
        if result.year != expected_year:
            raise ValueError("annual results must be consecutive and start at year 1")
        from .vector import Columns
        if isinstance(result.households,Columns):
            if config.mode!="fixed_initial" or result.households.sample.h!=initial_households:
                raise ValueError("列式快照需要相同固定样本")
            history.append(replace(history[0], year=expected_year))
            continue
        households = tuple(row.household for row in result.households)
        if config.mode=="fixed_initial" and len(households)==len(initial_households) and all(
            h.id==start.id and h.weight==start.weight and h.group==start.group
            for h,start in zip(households,initial_households)):
            history.append(replace(history[0],year=expected_year))
            continue
        if len(households)!=len(initial_ids) or {household.id for household in households} != initial_ids:
            raise ValueError("household ids must remain stable across snapshots")
        if config.update_timing == "initial_only":
            current, targets = previous, first_targets
            actual = _actual_shares(households, current, config.quantile_weight or "household")
            deviations = (
                tuple(value - target for value, target in zip(actual, targets))
                if targets else None
            )
        else:
            incomes = {row.household.id: row.income for row in result.households}
            current, targets, actual, deviations = assign_groups(
                households, incomes, config, year=expected_year)
        history.append(_snapshot(
            expected_year, initial_groups, current, households, targets, actual,
            deviations, config, thresholds=_thresholds_for(config, expected_year),
        ))
        previous = current
    return tuple(history)


def _snapshot(year, initial_groups, assignments, households, targets, actual, deviations, config,
              thresholds=None):
    rows = tuple(
        HouseholdGrouping(household.id, initial_groups[household.id], assignments[household.id])
        for household in households
    )
    return GroupSnapshot(
        year, rows, targets, actual, deviations, config.mode, config.income_measure,
        config.update_timing,
        config.thresholds if thresholds is None else thresholds,
        config.quantile_weight, config.tie_method,
    )


@dataclass(frozen=True)
class MobilityMatrix:
    from_year: int
    to_year: int
    group_ids: tuple[str, ...]
    weighted_households: tuple[tuple[float, ...], ...]
    weighted_population: tuple[tuple[float, ...], ...]
    upward_households: float
    downward_households: float
    unchanged_households: float
    upward_population: float
    downward_population: float
    unchanged_population: float
    upward_household_share: float | None
    downward_household_share: float | None
    unchanged_household_share: float | None
    upward_population_share: float | None
    downward_population_share: float | None
    unchanged_population_share: float | None
    household_share_reason: str | None
    population_share_reason: str | None
    weighted_household_total: float
    weighted_population_total: float


def mobility_between(
    history: tuple[GroupSnapshot, ...],
    households: tuple[HouseholdAgent, ...],
    from_year: int,
    to_year: int,
) -> MobilityMatrix:
    snapshots = {snapshot.year: snapshot for snapshot in history}
    if from_year not in snapshots or to_year not in snapshots:
        raise ValueError("both mobility years must exist in group history")
    ids = {household.id for household in households}
    if len(ids) != len(households):
        raise ValueError("household ids must be unique")
    before = snapshots[from_year].current_by_id
    after = snapshots[to_year].current_by_id
    if set(before) != ids or set(after) != ids:
        raise ValueError("group history must contain every stable household id")
    if any(group not in GROUPS for group in (*before.values(), *after.values())):
        raise ValueError("group history contains an unknown income group")
    indices = {group: index for index, group in enumerate(GROUPS)}
    matrix_hh = [[[] for _ in GROUPS] for _ in GROUPS]
    matrix_pop = [[[] for _ in GROUPS] for _ in GROUPS]
    upward_hh, downward_hh, same_hh = [], [], []
    upward_pop, downward_pop, same_pop = [], [], []
    for household in households:
        origin, target = indices[before[household.id]], indices[after[household.id]]
        matrix_hh[origin][target].append(household.weight)
        matrix_pop[origin][target].append(household.weight * household.people)
        if target > origin:
            upward_hh.append(household.weight)
            upward_pop.append(household.weight * household.people)
        elif target < origin:
            downward_hh.append(household.weight)
            downward_pop.append(household.weight * household.people)
        else:
            same_hh.append(household.weight)
            same_pop.append(household.weight * household.people)
    hh_total = fsum(household.weight for household in households)
    pop_total = fsum(household.weight * household.people for household in households)
    hh_matrix = tuple(tuple(fsum(cell) for cell in row) for row in matrix_hh)
    pop_matrix = tuple(tuple(fsum(cell) for cell in row) for row in matrix_pop)
    if not isclose(fsum(map(fsum, hh_matrix)), hh_total, rel_tol=1e-12, abs_tol=1e-9):
        raise ArithmeticError("weighted household mobility matrix does not reconcile")
    if not isclose(fsum(map(fsum, pop_matrix)), pop_total, rel_tol=1e-12, abs_tol=1e-9):
        raise ArithmeticError("weighted population mobility matrix does not reconcile")

    def share(value, total):
        return value / total if total > 0 else None

    up_hh, down_hh, unchanged_hh = fsum(upward_hh), fsum(downward_hh), fsum(same_hh)
    up_pop, down_pop, unchanged_pop = fsum(upward_pop), fsum(downward_pop), fsum(same_pop)
    return MobilityMatrix(
        from_year, to_year, tuple(GROUPS), hh_matrix, pop_matrix,
        up_hh, down_hh, unchanged_hh, up_pop, down_pop, unchanged_pop,
        share(up_hh, hh_total), share(down_hh, hh_total), share(unchanged_hh, hh_total),
        share(up_pop, pop_total), share(down_pop, pop_total), share(unchanged_pop, pop_total),
        None if hh_total > 0 else "无加权家庭分母",
        None if pop_total > 0 else "无加权人口分母",
        hh_total, pop_total,
    )
