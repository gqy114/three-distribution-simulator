"""按收入阶层配置消费比例的框架（第三阶段任务 7）。

两种已实现模式：

- ``uniform_fraction``：五组共用同一比例，等价于旧的 ``spending_fraction`` 浮点数；
- ``group_fraction``：五组各自显式给出比例，必须恰好覆盖 ``GROUPS`` 的五个阶层。

约定：

- 比例必须有限且位于 ``[0, 1]``；缺失、重复、多余阶层、非法类型一律报错，不设默认值。
- 消费比例按**家庭初始分组**（``HouseholdAgent.group``）选择；统计层的动态分组只改变
  统计口径，不改变家庭的政策资格，也不改变消费比例归属。
- 下列候选机制尚未获得老师确认，只保留名称并在配置时报错，绝不默认启用：
  ``basic_plus_mpc``（基础消费额 + 边际消费倾向）、``dissaving_from_savings``（动用储蓄）、
  ``minimum_liquid_buffer``（最低流动资产保留）。宏观居民消费率不得直接当作家庭消费率
  或边际消费倾向。
"""

from collections.abc import Mapping
from dataclasses import dataclass
from math import isfinite

from reference.model import GROUPS

SUPPORTED_MODES = ("uniform_fraction", "group_fraction")
PENDING_MODES = ("basic_plus_mpc", "dissaving_from_savings", "minimum_liquid_buffer")


def _fraction(value, context: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(context + " must be a finite number in [0, 1]")
    value = float(value)
    if not isfinite(value) or not 0.0 <= value <= 1.0:
        raise ValueError(context + " must be a finite fraction in [0, 1]")
    return value


@dataclass(frozen=True)
class ConsumptionPolicy:
    """显式消费策略；与旧 ``spending_fraction`` 浮点数并存，二者不可同时给出。"""

    mode: str
    fraction: float | None = None
    fractions: tuple[tuple[str, float], ...] | Mapping[str, float] | None = None

    def __post_init__(self):
        if not isinstance(self.mode, str) or not self.mode:
            raise ValueError("consumption mode must be explicitly configured")
        if self.mode in PENDING_MODES:
            raise ValueError(
                "consumption mode " + self.mode
                + " is a candidate mechanism awaiting teacher confirmation; not enabled"
            )
        if self.mode not in SUPPORTED_MODES:
            raise ValueError(
                "unsupported consumption mode: " + self.mode
                + "; supported: " + ", ".join(SUPPORTED_MODES)
            )
        if self.mode == "uniform_fraction":
            if self.fractions is not None:
                raise ValueError("uniform_fraction must not define group fractions")
            if self.fraction is None:
                raise ValueError("uniform_fraction requires fraction")
            object.__setattr__(self, "fraction", _fraction(self.fraction, "fraction"))
            return
        if self.fraction is not None:
            raise ValueError("group_fraction must not define a single fraction")
        if self.fractions is None:
            raise ValueError("group_fraction requires fractions for all five groups")
        pairs = tuple(self.fractions.items()) if isinstance(self.fractions, Mapping) else tuple(self.fractions)
        mapping = {}
        for pair in pairs:
            try:
                group, value = pair
            except (TypeError, ValueError):
                raise ValueError("group_fraction expects (group, fraction) pairs") from None
            if group in mapping:
                raise ValueError("group_fraction has duplicate group: " + str(group))
            mapping[group] = value
        if set(mapping) != set(GROUPS):
            missing = sorted(set(GROUPS) - set(mapping))
            extra = sorted(set(mapping) - set(GROUPS))
            raise ValueError(
                "group_fraction must define exactly the five groups; missing="
                + ",".join(missing) + " extra=" + ",".join(extra)
            )
        normalized = tuple(
            (group, _fraction(mapping[group], "fraction for " + group)) for group in GROUPS
        )
        object.__setattr__(self, "fractions", normalized)

    def fraction_for(self, group: str) -> float:
        """返回指定初始分组的消费比例。"""
        if self.mode == "uniform_fraction":
            return float(self.fraction)  # type: ignore[arg-type]
        values = dict(self.fractions)  # type: ignore[arg-type]
        if group not in values:
            raise ValueError("unknown group: " + str(group))
        return float(values[group])

    def as_dict(self) -> dict:
        """可序列化表示（用于报告、保存与导出）。"""
        if self.mode == "uniform_fraction":
            return {"mode": self.mode, "fraction": float(self.fraction)}  # type: ignore[arg-type]
        return {
            "mode": self.mode,
            "fractions": {group: value for group, value in self.fractions},  # type: ignore[union-attr]
        }


def normalise_spending_fraction(value) -> float | ConsumptionPolicy:
    """把 ``Rules.spending_fraction`` 规范为浮点比例或 ``ConsumptionPolicy``。"""
    if isinstance(value, ConsumptionPolicy):
        return value
    return _fraction(value, "spending_fraction")


def consumption_fraction(rules, group: str) -> float:
    """按规则与家庭**初始分组**返回当年消费比例。"""
    value = normalise_spending_fraction(rules.spending_fraction)
    if isinstance(value, ConsumptionPolicy):
        return value.fraction_for(group)
    return float(value)
