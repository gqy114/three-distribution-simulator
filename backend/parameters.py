"""Two presentation levels over the same validated domain configuration."""

from reference.model import DEFAULT_RATES

from .requests import Changes, Options, Secondary, Third

POLICY_FIELDS = tuple(Changes.model_fields)
ALIASES = {
    "scenario": "template",
    "strength": "intensity",
    "amount": "donation_yuan",
    "intervention": "intervention_year",
    **{f"tax{i}": f"rates.{i}" for i in range(5)},
    **{f"tax{i}Limit": f"thresholds.{i}" for i in range(4)},
    "tax_rates": "rates",
    "tax_thresholds": "thresholds",
}

SOURCE = "docs/PARAMETERS.md"


def item(
    key,
    label,
    unit,
    desc,
    status="待确认",
    default=None,
    low=None,
    high=None,
    *,
    core=False,
    editable=True,
    source=SOURCE,
    step=None,
):
    field = key.split(".")[1] if key.startswith("baseline.") else key
    if field in (
        "tax_base",
        "deduction",
        "medical_scope",
        "donation_funding",
        "grouping.income_measure",
    ):
        editable = False
    policy = field in POLICY_FIELDS or field == "intervention_year"
    category = (
        "READ_ONLY"
        if not editable
        else "POLICY"
        if policy
        else "INITIALIZATION"
        if field
        in (
            "households",
            "accounts",
            "seed",
            "initial_incomes",
            "debt_half_width",
            "years",
        )
        else "MODEL"
    )
    return {
        "simulateBaselineEditable": editable,
        "baselineEditable": editable and field != "medical_standard",
        "supportsIntervention": policy,
        "requiresReinitialization": category in ("MODEL", "INITIALIZATION"),
        "implemented": True,
        "policyPath": ("policy." + field if field in POLICY_FIELDS else field)
        if policy
        else None,
        "range": desc,
        "key": key,
        "label": label,
        "description": desc,
        "unit": {
            "元": "CNY",
            "元/年": "CNY/household/year",
            "元/户/年": "CNY/household/year",
            "户": "household",
        }.get(unit, unit),
        "category": category,
        "visibility": "ordinary" if core else "professional",
        "defaultValue": default,
        "min": low,
        "max": high,
        "step": step,
        "confirmationStatus": status,
        "source": source,
        "editable": editable,
    }


PARAMETERS = [
    item(
        f"baseline.rates.{i}",
        f"第{i + 1}档边际税率",
        "ratio",
        "严格递增，初值上下5个百分点",
        "老师确认",
        r,
        round(r - 0.05, 2),
        round(r + 0.05, 2),
        core=True,
    )
    for i, r in enumerate(DEFAULT_RATES)
] + [
    item(
        "baseline.intensity",
        "第三次分配强度",
        "倍",
        "只调整高收入户的逐户基准捐赠额",
        low=0,
        core=True,
    ),
    item(
        "intervention_year",
        "政策切换时点",
        "年",
        "首个受影响的年末为 N+1",
        "团队决定",
        low=0,
        high=50,
        core=True,
        step=1,
        source="backend/README.md",
    ),
    item(
        "baseline.medical_standard",
        "社保医保标准",
        "元/户/年",
        "比较基准固定1500，政策可覆盖；单路径允许敏感性输入",
        "暂定",
        1500,
        0,
        core=True,
    ),
    item(
        "years", "模拟年数", "年", "含第0年初始快照", "老师确认", low=0, high=50, step=1
    ),
    item(
        "labor_growth",
        "劳动收入增长率",
        "ratio",
        "基期劳动收入按年复利",
        "老师确认",
        0.05,
        editable=False,
    ),
    item(
        "return_rate",
        "资产收益率",
        "ratio",
        "按期初财富计提",
        "老师确认",
        0.02,
        editable=False,
    ),
    item(
        "medical_fraction",
        "专项比例",
        "ratio",
        "取实际税款的比例",
        "老师确认",
        0.10,
        editable=False,
    ),
    item(
        "baseline.tax_schedule",
        "税制",
        "枚举",
        "对比基准仅允许 five_bracket",
        "团队决定",
    ),
    item(
        "baseline.tax_base",
        "计税依据",
        "枚举",
        "primary_income 合并或候选 labor_capital 分列、labor_only 仅劳动",
        "候选",
    ),
    item(
        "baseline.deduction",
        "捐赠扣除时点",
        "枚举",
        "目前只支持 same_year_no_carry",
        "候选",
    ),
    item("baseline.medical_scope", "受益范围", "枚举", "低收入家庭 low", "老师确认"),
    item(
        "baseline.donation_funding",
        "捐赠可用资金",
        "枚举",
        "目前仅支持 liquid_before_deduction",
        "候选",
    ),
    item("grouping.mode", "统计方案", "枚举", "固定标签、阈值或加权分位", "候选"),
    item("grouping.income_measure", "收入定义", "枚举", "仅 annual_income", "候选"),
    item("grouping.update_timing", "更新时间", "枚举", "首次或逐快照", "候选"),
    item(
        "grouping.quantile_weight",
        "分位权重",
        "枚举",
        "household 或 population",
        "候选",
    ),
    item("grouping.tie_method", "边界归属", "枚举", "lower 或 upper", "候选"),
    item(
        "baseline.debt_half_width",
        "负债扰动半宽",
        "ratio",
        "小于0.30，需逐户校验",
        low=0,
    ),
    item(
        "baseline.donation_yuan",
        "逐户基准捐赠额",
        "元/年",
        "统一金额或高收入户逐年表，与动态基准率互斥",
        low=0,
    ),
    item(
        "baseline.spending_fraction",
        "消费比例",
        "ratio",
        "统一比例或按初始组指定",
        low=0,
        high=1,
    ),
    item(
        "baseline.medical_surplus",
        "专项结余",
        "枚举",
        "carry 结转或 redistribute_low 补发",
        "候选",
    ),
    item(
        "baseline.charity",
        "公益流向",
        "枚举",
        "reserve 留存或 cash_equal_low 等额转移",
        "候选",
    ),
    item(
        "baseline.wealth_basis",
        "期初收益基数",
        "枚举",
        "历史 assets/net，候选 net_wealth 非负净额、gross_assets 总资产、fixed_assets 固定资产",
    ),
    item("baseline.thresholds", "四个税档门槛", "元", "严格递增，独立于分组阈值"),
    item("baseline.tax_threshold_schedule", "动态税档", "元", "按第1至N年完整输入"),
    item("grouping", "收入分组", "配置", "只改变统计分组，不改变政策资格", "候选"),
    item("grouping.thresholds", "分组门槛", "元", "仅固定阈值重分组时使用"),
    item("grouping.threshold_schedule", "逐年分组门槛", "元", "含初始年"),
    item("grouping.target_shares", "分位目标", "ratio", "五组比例和为1", low=0, high=1),
    item("initial_incomes", "初始分组收入", "元", "动态分组按家庭编号提供", low=0),
    item(
        "households",
        "初始家庭",
        "户",
        "每户必须指定人数、户权重和期初资产",
        "输入",
        low=1,
        high=5000,
    ),
    item("accounts", "期初账户", "元", "政府、专项和公益余额", "输入", low=0),
    item("seed", "样本种子", "整数", "仅记录外部样本生成来源，不在服务端抽样", "输入"),
]

RULE_SOURCE = "docs/PHASE4_2_RULE_STATUS.md"
for field, label, unit, desc, status, impacts in [
    (
        "exemption",
        "劳动免征额",
        "元/户/年",
        "非负，扣除前扣减，推荐金额60000",
        "RECOMMENDED_BY_TEACHER",
        ["tax", "donation"],
    ),
    (
        "exemption_unit",
        "免征对象",
        "枚举",
        "仅 household_year 按户年度",
        "TEAM_PROPOSAL",
        ["tax"],
    ),
    (
        "exemption_indexed",
        "免征额指数化",
        "布尔",
        "true 须指定年率，false 禁用年率",
        "TEAM_PROPOSAL",
        ["tax"],
    ),
    (
        "exemption_growth",
        "免征额年率",
        "ratio",
        "> -1，固定填0",
        "TBD",
        ["tax", "donation"],
    ),
    (
        "exemption_schedule",
        "逐年免征额",
        "元/户/年",
        "逐年非负，覆盖年率为0的标量",
        "TEAM_PROPOSAL",
        ["tax", "donation"],
    ),
    ("tax_growth", "税档年率", "ratio", "> -1，不能同时提交税档序列", "TBD", ["tax"]),
    (
        "capital_tax_rate",
        "财产性收入税率",
        "ratio",
        "0至1，仅分列可非零，20%为示例",
        "RECOMMENDED_BY_TEACHER",
        ["capitalTax"],
    ),
    (
        "minimum_consumption",
        "基本消费需求",
        "元/户/年",
        "非负，目标下限",
        "TBD",
        ["consumptionShortfall", "savingsChange"],
    ),
    (
        "allow_savings_drawdown",
        "允许储蓄补消费",
        "布尔",
        "true 或 false，最多补至储蓄耗尽",
        "RECOMMENDED_BY_TEACHER",
        ["savingsDrawdown", "consumptionShortfall"],
    ),
    (
        "priority",
        "支付顺序",
        "枚举",
        "basic_first 预留基本消费或 donation_first 先捐赠",
        "TEAM_PROPOSAL",
        ["actualDonation", "consumptionShortfall"],
    ),
    (
        "deduction_basis",
        "捐赠扣除对象",
        "枚举",
        "labor 仅劳动或 primary_income 合并",
        "TEAM_PROPOSAL",
        ["taxSaving"],
    ),
    (
        "donation_base_rate",
        "动态基准率",
        "ratio",
        "0至1，乘捐前税基，与逐户金额互斥，参考5%至10%",
        "RECOMMENDED_BY_TEACHER",
        ["donationBase", "taxSaving"],
    ),
]:
    PARAMETERS.append(
        dict(
            item(
                "baseline.candidate." + field,
                label,
                unit,
                desc,
                status,
                editable=field != "exemption_unit",
                source=RULE_SOURCE,
            ),
            affects=impacts,
        )
    )

for parameter in PARAMETERS:
    name = parameter["key"].removeprefix("baseline.").split(".")[0]
    status = parameter["confirmationStatus"]
    parameter["ruleStatus"] = {
        "老师确认": "CONFIRMED_BY_TEACHER",
        "团队决定": "TEAM_PROPOSAL",
        "候选": "TEAM_PROPOSAL",
    }.get(status, status if parameter["source"] == RULE_SOURCE else "TBD")
    parameter.setdefault(
        "affects",
        {
            "medical_fraction": ["medicalBalance"],
            "medical_standard": ["medicalBalance", "socialSecurityUse"],
            "medical_surplus": ["medicalBalance", "socialSecurityUse"],
            "medical_scope": ["socialSecurityUse"],
            "wealth_basis": ["totalIncome"],
            "labor_growth": ["totalIncome"],
            "return_rate": ["totalIncome"],
            "charity": ["charityTransfer"],
            "intensity": ["donation", "tax"],
            "donation_yuan": ["donation", "tax"],
            "rates": ["tax"],
            "thresholds": ["tax"],
            "tax_base": ["tax"],
            "tax_threshold_schedule": ["tax"],
            "grouping": ["groups"],
            "spending_fraction": ["actualConsumption", "savingsChange"],
        }.get(name, ["totalNetWealth"]),
    )


# 标识所推荐的具体选项，不为用户提交的任意值背书。
REFERENCE_OPTIONS = {
    "baseline.wealth_basis": "net_wealth",
    "baseline.thresholds": [36000, 144000, 300000, 420000],
    "baseline.tax_base": ["labor_capital", "labor_only"],
    "baseline.medical_surplus": "carry",
    "baseline.candidate.exemption": 60000,
    "baseline.candidate.capital_tax_rate": 0.20,
    "baseline.candidate.allow_savings_drawdown": True,
    "baseline.candidate.donation_base_rate": [0.05, 0.10],
}
for parameter in PARAMETERS:
    key = parameter["key"]
    parameter["autoApplyRecommendation"] = False
    parameter["currentValue"] = None
    parameter["exampleValue"] = None
    parameter["availability"] = (
        "read_only"
        if not parameter["editable"]
        else (
            "experimental"
            if key.startswith("baseline.candidate.")
            else "confirmed"
            if parameter["ruleStatus"] == "CONFIRMED_BY_TEACHER"
            else "pending"
        )
    )
    parameter["recommendedValue"] = REFERENCE_OPTIONS.get(key)
    if key.startswith("baseline.candidate."):
        field = key.rsplit(".", 1)[1]
        parameter.update(
            requiredWhen={
                "exemption": "labor_only | labor_capital",
                "exemption_unit": "labor_only | labor_capital",
                "deduction_basis": "labor_only | labor_capital",
                "capital_tax_rate": "labor_capital",
                "minimum_consumption": "minimum_consumption | allow_savings_drawdown | priority",
                "priority": "minimum_consumption | allow_savings_drawdown | priority",
                "allow_savings_drawdown": "minimum_consumption | allow_savings_drawdown | priority",
                "donation_base_rate": "donation_yuan omitted",
                "exemption_growth": "exemption_indexed=true",
            }.get(field),
            requiredWhenCandidate=Options.model_fields[field].is_required(),
            defaultValue=None,
            requiresExplicitInput=True,
        )
    if key == "baseline.tax_base":
        parameter.update(
            candidateOverride={
                "requires": "baseline.candidate",
                "category": "MODEL",
                "editable": True,
                "options": ["primary_income", "labor_capital", "labor_only"],
                "requiresReinitialization": True,
                "supportsIntervention": False,
            }
        )
    if key == "baseline.wealth_basis":
        parameter.update(
            requiresCandidate=False,
            ordinaryOptions=["net_wealth"],
            compatibilityOnly=["net", "assets"],
            legacyWarning="net 按有符号净财富计提，负财富时收益为负。仅用于历史回放或专业敏感性分析。",
        )
    if key in REFERENCE_OPTIONS:
        parameter.update(
            recommended=REFERENCE_OPTIONS[key],
            referenceOnly={
                "usage": "display_only",
                "kind": "range"
                if key.endswith("donation_base_rate")
                else "options"
                if key.endswith("tax_base")
                else "example",
            },
            recommendationStatus="RECOMMENDED_BY_TEACHER",
            source=RULE_SOURCE,
        )

TEMPLATES = [
    {
        "id": key,
        "name": name,
        "purpose": purpose,
        "changes": changes,
        "topLevel": ["intervention_year"] if key == "timing" else [],
        "requiresPolicy": key == "timing",
        "keep": "保持家庭、账户及未列参数一致",
        "observe": observe,
        "question": question,
    }
    for key, name, purpose, changes, observe, question in [
        (
            "reset",
            "维持基准",
            "检查重复性",
            [],
            ["policyEffects"],
            "两条路径在哪些年份重合？",
        ),
        (
            "tax",
            "提高最高档税率",
            "观察累进税",
            ["rates"],
            ["tax"],
            "哪些家庭进入最高档？",
        ),
        (
            "gift",
            "调整捐赠强度",
            "观察公益流向",
            ["intensity"],
            ["donation", "charityTransfer"],
            "筹集和到账相差多少？",
        ),
        (
            "joint",
            "税收与捐赠联动",
            "对比单项与联合效果",
            ["rates", "intensity"],
            ["tax", "donation"],
            "联合效果是否等于两项之和？",
        ),
        (
            "timing",
            "提前或延后干预",
            "观察作用时间",
            [],
            ["totalNetWealth"],
            "两次政策分别运行了几年？",
        ),
    ]
]


def template_changes(name, values, baseline):
    fields = next(t["changes"] for t in TEMPLATES if t["id"] == name)
    if set(values) != set(fields):
        raise ValueError("模板参数不符")
    if "rates" in fields and (
        values["rates"][:4] != baseline.rates[:4]
        or values["rates"][4] <= baseline.rates[4]
    ):
        raise ValueError("仅提高第五档")
    return values


def capabilities():
    fields = {p["key"] for p in PARAMETERS if p["editable"]}
    return {
        "supportedParameters": sorted(
            fields
            | set(ALIASES)
            | set(ALIASES.values())
            | set(POLICY_FIELDS)
            | {key.split(".")[1] for key in fields if key.startswith("baseline.")}
        ),
        "intensity": {"unit": "multiplier", "recommendedRange": [0, 2], "step": 0.1,
                      "description": "1 为基准，50 为50倍，不做百分数转换"},
        "aliases": ALIASES,
        "policyFields": list(POLICY_FIELDS),
        "secondary": list(Secondary.model_fields),
        "third": list(Third.model_fields),
        "outputLevels": ["summary", "full"],
        "candidateBehavior": {
            "summary": ["frame", "groups"],
            "full": ["frame", "groups", "trackedFlows"],
            "firstYear": 1,
        },
        "recommendedUsage": "display_only",
        "currentValueSource": "metadata.settings",
        "parameterStates": [
            "confirmed",
            "pending",
            "read_only",
            "experimental",
            "unimplemented",
        ],
        "candidateOnlyEditable": ["baseline.tax_base"],
    }
