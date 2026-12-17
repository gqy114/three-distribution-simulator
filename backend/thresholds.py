"""动态阈值时间序列工具（第三阶段任务 8）。

两条阈值序列相互独立：

- **所得税税档门槛**：由 ``Scenario.tax_threshold_schedule`` 提供，键为年末快照年份
  ``1..years``，必须完整覆盖，绝不自动随收入增长或编造通胀率；
- **收入阶层阈值**（仅统计分组）：由 ``GroupingConfig.threshold_schedule`` 提供，键为
  快照年份 ``0..years``，缺失年度报错，不静默延用。

未提供序列时沿用固定配置（``Rules.thresholds`` 与 ``GroupingConfig.thresholds``）。
固定配置与等值序列的计算结果必须逐字段一致。
"""

from collections.abc import Mapping


def _as_pairs(schedule, context: str):
    """把 Mapping 或 (year, thresholds) 序列规范为 (year, thresholds) 元组。"""
    if isinstance(schedule, Mapping):
        pairs = tuple(schedule.items())
    else:
        if isinstance(schedule, (str, bytes)):
            raise ValueError(context + " must be a mapping or (year, thresholds) pairs")
        try:
            pairs = tuple(schedule)
        except TypeError:
            raise ValueError(context + " must be a mapping or (year, thresholds) pairs") from None
    out = []
    for item in pairs:
        try:
            year, thresholds = item
        except (TypeError, ValueError):
            raise ValueError(context + " entries must be (year, thresholds) pairs") from None
        if type(year) is not int or year < 0:
            raise ValueError(context + " years must be non-negative integers")
        out.append((year, thresholds))
    if len({year for year, _ in out}) != len(out):
        raise ValueError(context + " has duplicate years")
    return tuple(out)


def normalise_tax_schedule(schedule, years: int, validator) -> dict[int, tuple]:
    """校验并规范化所得税税档时间序列：必须恰好覆盖 1..years。"""
    pairs = _as_pairs(schedule, "tax_threshold_schedule")
    schedule_dict = {year: validator(thresholds, "tax_threshold_schedule") for year, thresholds in pairs}
    expected = set(range(1, years + 1))
    actual = set(schedule_dict)
    if actual != expected:
        missing = sorted(expected - actual)
        extra = sorted(actual - expected)
        raise ValueError(
            "tax_threshold_schedule must cover exactly years 1.." + str(years)
            + "; missing=" + ",".join(map(str, missing))
            + " extra=" + ",".join(map(str, extra))
        )
    return schedule_dict


def normalise_income_schedule(schedule, validator) -> dict[int, tuple]:
    """校验并规范化收入阶层阈值时间序列（完整性在按年份取用时检查）。"""
    pairs = _as_pairs(schedule, "threshold_schedule")
    return {year: validator(thresholds, "threshold_schedule") for year, thresholds in pairs}


def require_income_years(schedule: dict[int, tuple], years: int) -> dict[int, tuple]:
    """要求收入阶层阈值序列恰好覆盖 0..years。"""
    expected = set(range(0, years + 1))
    actual = set(schedule)
    if actual != expected:
        missing = sorted(expected - actual)
        extra = sorted(actual - expected)
        raise ValueError(
            "threshold_schedule must cover exactly years 0.." + str(years)
            + "; missing=" + ",".join(map(str, missing))
            + " extra=" + ",".join(map(str, extra))
        )
    return schedule


def validate_tax_thresholds(value, context: str) -> tuple[float, ...]:
    """税档门槛：恰好四个、有限、正数、严格递增。"""
    if isinstance(value, (str, bytes)) or value is None:
        raise ValueError(context + " requires four explicit thresholds")
    try:
        items = tuple(value)
    except TypeError:
        raise ValueError(context + " requires four explicit thresholds") from None
    if len(items) != 4:
        raise ValueError(context + " requires exactly four thresholds")
    out = []
    for item in items:
        if isinstance(item, bool) or not isinstance(item, (int, float)):
            raise ValueError(context + " thresholds must be finite numbers")
        number = float(item)
        if not (number == number and abs(number) != float("inf")):
            raise ValueError(context + " thresholds must be finite numbers")
        out.append(number)
    if out[0] <= 0 or any(left >= right for left, right in zip(out, out[1:])):
        raise ValueError(context + " thresholds must be positive and strictly increasing")
    return tuple(out)


def validate_income_thresholds(value, context: str) -> tuple[float, ...]:
    """收入阶层阈值：恰好四个、有限、严格递增（与既有固定阈值校验一致）。"""
    if isinstance(value, (str, bytes)) or value is None:
        raise ValueError(context + " requires four explicit thresholds")
    try:
        items = tuple(value)
    except TypeError:
        raise ValueError(context + " requires four explicit thresholds") from None
    if len(items) != 4:
        raise ValueError(context + " requires exactly four thresholds")
    out = []
    for item in items:
        if isinstance(item, bool) or not isinstance(item, (int, float)):
            raise ValueError(context + " thresholds must be finite numbers")
        number = float(item)
        if not (number == number and abs(number) != float("inf")):
            raise ValueError(context + " thresholds must be finite numbers")
        out.append(number)
    if any(left >= right for left, right in zip(out, out[1:])):
        raise ValueError(context + " thresholds must be strictly increasing")
    return tuple(out)
