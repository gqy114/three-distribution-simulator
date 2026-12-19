"""仅返回稳定字段名与白名单消息，不转发异常文本。"""

from itertools import pairwise

from reference.model import DEFAULT_RATES

from .consumption import normalise_spending_fraction
from .formulas import initial_debt
from .requests import Batch, Comparison, Interaction


class Invalid(ValueError):
    def __init__(self, code, field, message):
        super().__init__(message)
        self.code, self.field, self.message = code, field, message


def classify(loc, kind):
    if "grouping" in loc or "initial_incomes" in loc:
        return Invalid(
            "INVALID_GROUPING", "grouping", "请检查分组规则、收入和逐年门槛。"
        )
    if kind == "extra_forbidden" and set(loc) & {
        "policy",
        "secondary",
        "third",
        "changes",
    }:
        return Invalid(
            "UNSUPPORTED_POLICY",
            "policy",
            "该参数不能用于政策调整，模型假设请在基准配置中指定。",
        )
    if kind == "missing":
        return Invalid("MISSING_PARAMETER", str(loc[-1]), "缺少必要参数，请补全请求。")
    for key, code, msg in (
        (
            "rates",
            "INVALID_TAX_RATE_RANGE",
            "请提供五个税率，各档允许上下浮动五个百分点。",
        ),
        ("intervention_year", "INVALID_YEAR", "切换时点须为仿真期内的整数。"),
        ("years", "INVALID_YEAR", "年份须为0至50的整数。"),
        ("thresholds", "INVALID_THRESHOLDS", "税档门槛须为四个严格递增的正数。"),
        ("tax_threshold_schedule", "INVALID_THRESHOLDS", "动态税档须完整覆盖各年度。"),
        (
            "spending_fraction",
            "INVALID_CONSUMPTION",
            "消费比例须在0和1之间，分组输入须覆盖五组。",
        ),
        ("epsilon", "INVALID_DEBT", "负债扰动超出允许范围。"),
        ("debt_half_width", "INVALID_DEBT", "负债扰动半宽须在0至0.30之间，不含上界。"),
        ("experiments", "INVALID_EXPERIMENT", "请核对实验组合与实验数量。"),
    ):
        if key in loc:
            return Invalid(code, key, msg)
    if tuple(loc[-1:]) == ("households",):
        return Invalid(
            "INVALID_HOUSEHOLD_COUNT", "households", "家庭数量须在1至5000之间。"
        )
    return Invalid("INVALID_INPUT", "request", "请检查输入字段、类型和范围。")


def validate_request(req):
    base = req.baseline
    if getattr(req, "intervention_year", 0) > req.years:
        raise classify(["intervention_year"], "")
    if isinstance(req, (Interaction, Batch)) and req.output_level != "full":
        raise Invalid(
            "INVALID_EXPERIMENT", "output_level", "批量与交互分析仅支持完整输出。"
        )
    if (
        isinstance(req, Comparison)
        and req.template == "timing"
        and not req.policy.model_fields_set
    ):
        raise Invalid("INVALID_EXPERIMENT", "policy", "时点实验须提供要移动的政策。")
    try:
        req.grouping.domain()
        if req.grouping.mode != "fixed_initial" and (
            not req.initial_incomes
            or set(req.initial_incomes) != {h.id for h in req.households}
        ):
            raise ValueError()
        if (
            req.grouping.threshold_schedule is not None
            and len(req.grouping.threshold_schedule) != req.years + 1
        ):
            raise ValueError()
    except ValueError:
        raise classify(["grouping"], "") from None
    if base.tax_schedule == "five_bracket":
        for field in (
            "thresholds",
            "tax_base",
            "medical_standard",
            "medical_scope",
            "medical_surplus",
            "deduction",
            "charity",
            "donation_funding",
        ):
            if getattr(base, field) is None:
                raise classify([field], "missing")
    if (
        isinstance(req, (Comparison, Interaction, Batch))
        and base.medical_standard != 1500
    ):
        raise Invalid(
            "INVALID_EXPERIMENT",
            "baseline.medical_standard",
            "比较基准须采用每户1500元标准和五档税制。",
        )
    try:
        normalise_spending_fraction(base.domain()["spending_fraction"])
    except ValueError:
        raise classify(["spending_fraction"], "") from None
    for h in req.households:
        try:
            initial_debt(
                h.group,
                h.fixed_assets,
                epsilon=h.epsilon,
                half_width=base.debt_half_width,
            )
        except ValueError:
            raise classify(["epsilon"], "") from None
    configs = [base]
    if isinstance(req, Comparison):
        configs.append(req.policy)
    if isinstance(req, Interaction):
        configs.append(req.secondary)
    if isinstance(req, Batch):
        for e in req.experiments:
            if e.intervention_year is not None and e.intervention_year > req.years:
                raise classify(["intervention_year"], "")
            configs.append(e.changes)
    for c in configs:
        if c.rates and base.tax_schedule == "five_bracket":
            if any(x >= y for x, y in pairwise(c.rates)):
                raise Invalid(
                    "INVALID_TAX_RATE_ORDER", "rates", "所得税各档税率必须严格递增。"
                )
            if any(abs(x - y) > 0.05 + 1e-12 for x, y in zip(c.rates, DEFAULT_RATES)):
                raise classify(["rates"], "")
        if (
            c.tax_threshold_schedule is not None
            and len(c.tax_threshold_schedule) != req.years
        ):
            raise classify(["tax_threshold_schedule"], "")
        if (
            c is not base
            and c.thresholds
            and (c.tax_threshold_schedule or base.tax_threshold_schedule)
        ):
            raise Invalid(
                "INVALID_THRESHOLDS",
                "thresholds",
                "动态税档已启用，请直接提交完整年度表。",
            )
        for row in ([c.thresholds] if c.thresholds else []) + (
            c.tax_threshold_schedule or []
        ):
            if row[0] <= 0 or any(a >= b for a, b in pairwise(row)):
                raise classify(["thresholds"], "")
