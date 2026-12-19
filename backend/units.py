"""比例用小数，只有显式要求展示时才转成百分比或百分点。"""

from math import isfinite

UNITS = {
    "money": "CNY",
    "mean": "CNY/household",
    "annualMean": "CNY/household/year",
    "flow": "CNY/year",
    "households": "household",
    "population": "person",
    "ratio": "ratio",
    "percent": "percent",
    "points": "percentage_point",
    "index": "index",
}
POINTS = UNITS["points"]
PERCENT_SCALE = 100.0


def changes(before, after, share):
    delta = after.value - before.value if before.available and after.available else None
    reason = before.reason or after.reason
    if delta is not None and before.value <= 0:
        reason = "基准为零或负值，不计算相对变化"
    relative = delta / before.value if delta is not None and before.value > 0 else None
    if relative is not None and not isfinite(relative):
        relative = None
        reason = "相对变化超出表示范围"
    return {
        "absoluteChange": delta,
        "relativeChange": relative,
        "relativeReason": reason,
        "percentagePointChange": delta * PERCENT_SCALE
        if share and delta is not None
        else None,
    }
