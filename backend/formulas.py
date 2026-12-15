"""已确认的公式。调用方必须显式提供税档门槛与负债扰动配置。"""
from math import isfinite

from reference.model import DEFAULT_RATES, debt_for, tax, validate_rates


def five_bracket_tax(base, thresholds, rates=DEFAULT_RATES):
    checked = validate_rates(rates)
    if any(abs(actual - initial) > 0.05 + 1e-12
           for actual, initial in zip(checked, DEFAULT_RATES)):
        raise ValueError("rate exceeds its five percentage point band")
    return tax(base, checked, thresholds)


def deduction_saving(base, deductible, thresholds, rates=DEFAULT_RATES):
    """deductible 为规则层已确定的本期可扣金额。"""
    if not isfinite(deductible) or deductible < 0:
        raise ValueError("deductible must be finite and non-negative")
    return (five_bracket_tax(base, thresholds, rates)
            - five_bracket_tax(max(0, base - deductible), thresholds, rates))


def initial_debt(group, fixed_assets, *, epsilon, half_width):
    if half_width is None or not 0 <= half_width < 0.30:
        raise ValueError("configure debt band, or explicitly select zero perturbation")
    if not isfinite(epsilon) or abs(epsilon) > half_width:
        raise ValueError("household perturbation exceeds configured bound")
    return debt_for(group, fixed_assets, epsilon=epsilon, delta=half_width or None)
