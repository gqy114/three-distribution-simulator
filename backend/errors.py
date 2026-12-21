"""仅返回稳定字段名与白名单消息，不转发异常文本。"""

from itertools import pairwise

from reference.model import DEFAULT_RATES

from .consumption import ConsumptionPolicy, normalise_spending_fraction
from .formulas import initial_debt
from .requests import Batch, Comparison, Interaction


class Invalid(ValueError):
    def __init__(self, code, field, message):
        super().__init__(message)
        self.code, self.field, self.message = code, field, message


def classify(loc, kind):
    loc = tuple(loc)
    if loc[:1] == ("body",):
        loc = loc[1:]
    # 不回显未知键、逐户表中的家庭 ID 或联合类型内部标签。
    if kind == "extra_forbidden":
        loc = loc[:-1]
    for key in ("donation_yuan", "spending_fraction", "initial_incomes"):
        if key in loc:
            loc = loc[: loc.index(key) + 1]
            break
    path = ".".join(map(str, loc)) if loc and kind != "json_invalid" else "request"

    if "grouping" in loc or "initial_incomes" in loc:
        return Invalid("INVALID_GROUPING", path, "请检查分组规则、收入和逐年门槛。")
    if kind == "extra_forbidden" and set(loc) & {
        "policy",
        "secondary",
        "third",
        "changes",
    }:
        return Invalid(
            "UNSUPPORTED_POLICY",
            path,
            "该参数不能用于政策调整，模型假设请在基准配置中指定。",
        )
    if "wealth_basis" in loc and kind != "missing":
        return Invalid(
            "INVALID_WEALTH_BASIS",
            "baseline.wealth_basis",
            "请选择 net_wealth、gross_assets、fixed_assets 或历史 net、assets。",
        )
    if "candidate" in loc:
        name = loc[2] if len(loc) > 2 else "candidate"
        field = path
        if kind == "missing":
            return Invalid(
                "MISSING_PARAMETER", field, "缺少候选配置必填项，请补全该字段。"
            )
        hint = {
            "tax_growth": "税档年率必须为大于 −1 的有限数。",
            "exemption_growth": "免征额年率必须为大于 −1 的有限数。",
            "capital_tax_rate": "财产性收入比例税率须在 0 至 1 之间。",
            "donation_base_rate": "捐赠基准率须在 0 至 1 之间。",
            "deduction_basis": "请选择 labor 或 primary_income 作为扣除对象。",
            "priority": "支付顺序须为 basic_first 或 donation_first。",
            "exemption_unit": "免征单位目前只支持 household_year。",
            "minimum_consumption": "最低消费须为非负有限金额。",
            "exemption": "免征额须为非负有限金额。",
            "allow_savings_drawdown": "是否动用储蓄须为布尔值。",
        }.get(name, "请核对候选参数的名称、类型和取值。")
        return Invalid("INVALID_CANDIDATE", field, hint)
    if kind == "missing":
        return Invalid("MISSING_PARAMETER", path, "缺少必要参数，请补全请求。")
    if "rates" in loc and kind in ("float_type", "float_parsing", "list_type", "null"):
        return Invalid(
            "INVALID_PARAMETER_TYPE",
            path,
            "请提交五个数字组成的税率数组，例如 5% 填数字 0.05，不接受字符串。",
        )
    for key, code, msg in (
        (
            "donation_yuan",
            "INVALID_DONATION_AMOUNT",
            "捐赠金额须为非负有限数（元），逐户表须覆盖每个高收入家庭和全部年度。",
        ),
        (
            "intensity",
            "INVALID_DONATION_INTENSITY",
            "捐赠强度须为非负有限数，请勿填写字符串或百分号。",
        ),
        (
            "medical_standard",
            "INVALID_MEDICAL_STANDARD",
            "社保医保标准须为非负有限数，单位为元/户/年。",
        ),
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
            return Invalid(code, path, msg)
    if tuple(loc[-1:]) == ("households",):
        return Invalid(
            "INVALID_HOUSEHOLD_COUNT", "households", "家庭数量须在1至5000之间。"
        )
    return Invalid("INVALID_INPUT", path, "请检查输入字段、类型和范围。")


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
    for key in sorted(base.model_fields_set):
        if getattr(base, key) is None:
            raise classify(["baseline", key], "null")
    if isinstance(base.donation_yuan, dict):
        if set(base.donation_yuan) != {
            h.id for h in req.households if h.group == "high"
        } or any(len(v) != req.years for v in base.donation_yuan.values()):
            raise classify(["baseline", "donation_yuan"], "")
    config = base.candidate
    if config is not None:
        if base.tax_schedule != "five_bracket":
            raise Invalid(
                "INVALID_CANDIDATE", "baseline.candidate", "候选机制仅适用于五档税制。"
            )
        config = base.candidate.resolve(base.tax_base)

        def reject(field, message):
            raise Invalid("INVALID_CANDIDATE", "baseline.candidate." + field, message)

        if config.exemption_schedule is not None:
            if len(config.exemption_schedule) != req.years:
                reject(
                    "exemption_schedule", "免征额序列须覆盖全部计算年度，不含第 0 年。"
                )
            if config.exemption_growth:
                reject("exemption_growth", "提供免征额序列时年率必须填 0。")
        if (config.donation_base_rate is None) == (base.donation_yuan is None):
            reject("donation_base_rate", "动态基准率与逐户捐赠金额必须且只能提供一项。")
        if base.tax_base != "labor_capital" and config.capital_tax_rate:
            reject("capital_tax_rate", "仅劳动与财产分列计税时可设非零财产税率。")
        if config.deduction_basis != (
            "primary_income" if base.tax_base == "primary_income" else "labor"
        ):
            reject("deduction_basis", "合并税基须扣初次收入，分列时仅扣劳动税基。")
        if base.tax_base == "primary_income" and (
            config.exemption
            or config.exemption_growth
            or config.exemption_schedule is not None
        ):
            reject("exemption", "合并税基不适用劳动免征额，请填零并省略序列。")
    elif base.tax_base in ("labor_capital", "labor_only"):
        raise Invalid(
            "MISSING_PARAMETER",
            "baseline.candidate",
            "劳动分税模式需要完整的候选配置。",
        )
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
                raise classify(["baseline", field], "missing")
    if (
        isinstance(req, (Comparison, Interaction, Batch))
        and base.medical_standard != 1500
    ):
        raise Invalid(
            "INVALID_EXPERIMENT",
            "baseline.medical_standard",
            "比较基准须采用每户1500元标准和五档税制。",
        )
    if not config and base.donation_yuan is None:
        raise classify(["baseline", "donation_yuan"], "missing")
    try:
        normalise_spending_fraction(
            ConsumptionPolicy("group_fraction", fractions=base.spending_fraction)
            if isinstance(base.spending_fraction, dict)
            else base.spending_fraction
        )
    except ValueError:
        raise classify(["baseline", "spending_fraction"], "") from None
    for i, h in enumerate(req.households):
        try:
            initial_debt(
                h.group,
                h.fixed_assets,
                epsilon=h.epsilon,
                half_width=base.debt_half_width,
            )
        except ValueError:
            raise classify(["households", i, "epsilon"], "") from None
    configs = [(("baseline",), base)]
    if isinstance(req, Comparison):
        configs.append((("policy",), req.policy))
    if isinstance(req, Interaction):
        configs.extend([(("secondary",), req.secondary), (("third",), req.third)])
    if isinstance(req, Batch):
        for i, e in enumerate(req.experiments):
            if e.intervention_year is not None and e.intervention_year > req.years:
                raise classify(["experiments", i, "intervention_year"], "")
            configs.append((("experiments", i, "changes"), e.changes))
    for prefix, c in configs:
        for key in sorted(c.model_fields_set) if c is not base else ():
            if getattr(c, key) is None:
                raise classify((*prefix, key), "null")
        if isinstance(req, Interaction) and c is req.third:
            continue
        if (
            config
            and config.tax_growth is not None
            and c.tax_threshold_schedule is not None
        ):
            raise Invalid(
                "INVALID_CANDIDATE",
                "baseline.candidate.tax_growth",
                "税档年率和逐年税档序列不能同时启用。",
            )
        if c.rates and base.tax_schedule == "five_bracket":
            if any(x >= y for x, y in pairwise(c.rates)):
                raise Invalid(
                    "INVALID_TAX_RATE_ORDER",
                    ".".join(map(str, (*prefix, "rates"))),
                    "所得税各档税率必须严格递增。",
                )
            if any(abs(x - y) > 0.05 + 1e-12 for x, y in zip(c.rates, DEFAULT_RATES)):
                raise classify([*prefix, "rates"], "")
        if (
            c.tax_threshold_schedule is not None
            and len(c.tax_threshold_schedule) != req.years
        ):
            raise classify([*prefix, "tax_threshold_schedule"], "")
        if (
            c is not base
            and c.thresholds
            and (c.tax_threshold_schedule or base.tax_threshold_schedule)
        ):
            raise Invalid(
                "INVALID_THRESHOLDS",
                ".".join(map(str, (*prefix, "thresholds"))),
                "动态税档已启用，请直接提交完整年度表。",
            )
        for row in ([c.thresholds] if c.thresholds else []) + (
            c.tax_threshold_schedule or []
        ):
            if row[0] <= 0 or any(a >= b for a, b in pairwise(row)):
                raise classify(
                    [
                        *prefix,
                        "thresholds"
                        if row is c.thresholds
                        else "tax_threshold_schedule",
                    ],
                    "",
                )
