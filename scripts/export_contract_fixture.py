"""导出后端序列化 JSON 夹具，供前端适配器测试与契约防漂移比对使用。

用法（仓库根目录）：
    python -B scripts/export_contract_fixture.py <输出路径> [--digest]
    python -B scripts/export_contract_fixture.py <输出路径> --full-json

夹具使用**虚拟测试样本**（3 户 × 50 年），不代表现实家庭分布或老师确认参数。
夹具是后端真实序列化输出的**前端可读投影**：保留 `backendTimeline.ts` 读取的全部键
（`units`、`baseline`/`intervention` 快照与每组字段），去掉前端不读取的
`policyEffects`/`funding`/`diagnostics`/`charts`/`grouping` 等大块字段，避免把
1 MB 以上的完整载荷提交进仓库。键顺序固定，文本可逐字节复现。

- 前端副本：`frontend/src/domain/__fixtures__/backend-payload.json`
- 后端防漂移：`tests/test_contract_fixture.py` 断言本脚本生成的投影 SHA-256。
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.grouping import GroupingConfig  # noqa: E402
from backend.serialization import build_comparison_payload, serialize_comparison  # noqa: E402
from backend.simulation import Accounts, HouseholdAgent, Rules, Scenario  # noqa: E402

THRESHOLDS = (30, 60, 100, 200)
RATES = (.05, .10, .20, .30, .35)
POLICY_RATES = (.10, .15, .25, .35, .40)
INTERVENTION_YEAR = 15

# 前端适配器读取的组级字段（见 frontend/src/domain/backendTimeline.ts）；后端快照组里
# 没有的传导字段（如 taxPaid）不强行补造，适配器按缺省 undefined 处理。
GROUP_KEYS = (
    "code",
    "assets",
    "assetsBasis",
    "wealthShare",
    "households",
    "householdShare",
    "netWealthWan",
    "population",
    "populationShare",
    "populationAvailable",
    "populationShareAvailable",
    "effectiveTaxRate",
    "taxableIncome",
    "taxPaid",
    "socialSecurityFund",
    "socialSecurityIncome",
    "socialSecurityUse",
    "savings",
    "propertyIncome",
)
FRAME_KEYS = (
    "year",
    "totalAssets",
    "totalHouseholds",
    "totalNetWealthWan",
    "wealthBasis",
)


def build_inputs():
    """构造确定性的虚拟样本输入（50 年、51 个快照）。"""
    households = (
        HouseholdAgent("h1", "low", 1, 2, 10, 100, 50, 0),
        HouseholdAgent("h2", "mid", 3, 1.5, 25, 300, 100, 0.01),
        HouseholdAgent("h3", "high", 4, 1, 150, 2000, 1000, 0),
    )
    rules = Rules(
        thresholds=THRESHOLDS,
        wealth_basis="net",
        debt_half_width=0.02,
        tax_base="primary_income",
        deduction="same_year_no_carry",
        tax_schedule="five_bracket",
        medical_standard=1500,
        medical_scope="low",
        medical_surplus="carry",
        charity="cash_equal_low",
        spending_fraction=.4,
        donation_funding="liquid_before_deduction",
    )
    baseline = Scenario(50, rules, RATES, 0, lambda _household, _year: 10)
    policy = Scenario(50, rules, POLICY_RATES, 0, lambda _household, _year: 10)
    grouping = GroupingConfig("fixed_initial", "annual_income", "each_snapshot")
    return households, Accounts(10000, 2000, 500), baseline, policy, grouping


def build_payload():
    """构造供前端夹具使用的后端比较载荷。"""
    households, accounts, baseline, policy, grouping = build_inputs()
    return build_comparison_payload(
        households,
        accounts,
        baseline,
        policy,
        intervention_year=INTERVENTION_YEAR,
        grouping=grouping,
    )


def serialize_full_payload() -> str:
    """返回后端正式序列化器生成的完整 JSON。"""
    households, accounts, baseline, policy, grouping = build_inputs()
    return serialize_comparison(
        households,
        accounts,
        baseline,
        policy,
        intervention_year=INTERVENTION_YEAR,
        grouping=grouping,
    )


def project(payload):
    """把完整后端载荷投影为前端适配器读取的子集（键顺序固定）。"""
    def frame(item):
        return {
            **{key: item[key] for key in FRAME_KEYS},
            "groups": [
                {key: group[key] for key in GROUP_KEYS if key in group}
                for group in item["groups"]
            ],
        }

    return {
        "contractVersion": payload["contractVersion"],
        "units": {
            "money": payload["units"]["money"],
            "shares": payload["units"]["shares"],
            "taxRates": payload["units"]["taxRates"],
            "households": payload["units"]["households"],
        },
        "baseline": [frame(item) for item in payload["baseline"]],
        "intervention": [frame(item) for item in payload["intervention"]],
    }


def serialize_projection(projected) -> str:
    return json.dumps(projected, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def projected_text() -> str:
    return serialize_projection(project(build_payload()))


def digest() -> str:
    return hashlib.sha256((projected_text() + "\n").encode("utf-8")).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", nargs="?", type=Path)
    parser.add_argument("--digest", action="store_true", help="打印投影文本的 SHA-256")
    parser.add_argument(
        "--full-json",
        action="store_true",
        help="写出 serialize_comparison() 的完整 JSON，而不是前端字段投影",
    )
    args = parser.parse_args()
    if args.digest and args.full_json:
        parser.error("--digest 不能与 --full-json 同时使用")
    if args.digest:
        print(digest())
        return 0
    if args.output is None:
        parser.error("需要输出路径或 --digest")
    text = (serialize_full_payload() if args.full_json else projected_text()) + "\n"
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(text, encoding="utf-8")
    print(f"wrote {args.output} ({len(text)} chars, sha256={hashlib.sha256(text.encode('utf-8')).hexdigest()})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
