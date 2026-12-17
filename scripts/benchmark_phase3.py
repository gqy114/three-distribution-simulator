"""第三阶段性能基线脚本（使用**虚拟测试数据**，不代表现实家庭分布或老师确认参数）。

用法（仓库根目录）：
    python -B scripts/benchmark_phase3.py [households=3000] [years=50]

输出：样本户数、仿真年数、各阶段耗时（秒）与 tracemalloc 峰值（MB）、测试环境。
"""

import platform
import sys
import time
import tracemalloc
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.experiment_store import DonationPolicy  # noqa: E402
from backend.experiments import ExperimentSpec, run_experiments  # noqa: E402
from backend.interaction_analysis import analyze_interaction  # noqa: E402
from backend.simulation import (  # noqa: E402
    Accounts,
    HouseholdAgent,
    Rules,
    Scenario,
    compare,
    simulate,
)
from reference.model import GROUPS  # noqa: E402

import random  # noqa: E402

GROUP_INCOMES = {
    "low": 20000.0,
    "lower_mid": 35000.0,
    "mid": 55000.0,
    "upper_mid": 90000.0,
    "high": 200000.0,
}
GROUP_SHARES = (0.175, 0.275, 0.30, 0.175, 0.075)


def make_test_households(count: int, seed: int = 20261216):
    """生成明确标注为测试数据的虚拟样本（固定种子，可复现）。"""
    rng = random.Random(seed)
    households = []
    for index in range(count):
        group = rng.choices(GROUPS, weights=GROUP_SHARES, k=1)[0]
        households.append(HouseholdAgent(
            id="test-" + str(index),
            group=group,
            people=rng.randint(1, 5),
            weight=1.0,
            labor0=GROUP_INCOMES[group] * rng.uniform(0.8, 1.2),
            savings=rng.uniform(0.0, 150000.0),
            fixed_assets=rng.uniform(0.0, 300000.0),
            epsilon=0.0,
        ))
    return tuple(households)


def measure(label: str, function):
    tracemalloc.start()
    tracemalloc.reset_peak()
    started = time.perf_counter()
    value = function()
    elapsed = time.perf_counter() - started
    current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    print(f"{label:34s} {elapsed:8.3f} s   peak {peak / (1024 * 1024):8.1f} MB")
    return value


def main() -> int:
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 3000
    years = int(sys.argv[2]) if len(sys.argv) > 2 else 50
    print("环境:", platform.platform(), "| Python", platform.python_version())
    print("样本:", count, "户（虚拟测试数据）| 年限:", years)
    households = make_test_households(count)
    rules = Rules(
        thresholds=(30000.0, 60000.0, 100000.0, 200000.0),
        wealth_basis="net",
        debt_half_width=0.0,
        tax_base="primary_income",
        deduction="same_year_no_carry",
        tax_schedule="five_bracket",
        medical_standard=1500,
        medical_scope="low",
        medical_surplus="carry",
        charity="cash_equal_low",
        spending_fraction=0.6,
        donation_funding="liquid_before_deduction",
    )
    baseline = Scenario(
        years, rules, (.05, .10, .20, .30, .35), 0.5,
        DonationPolicy("constant_amount", {"amount": 2000}),
    )
    policy = replace(
        baseline,
        rates=(.10, .15, .25, .35, .40),
        rules=replace(rules, medical_standard=2000),
    )
    accounts = Accounts(0.0, 0.0, 0.0)
    measure("simulate baseline", lambda: simulate(households, accounts, baseline))
    measure("compare baseline vs policy", lambda: compare(
        households, accounts, baseline, policy, intervention_year=15))
    measure("interaction (4 scenario paths)", lambda: analyze_interaction(
        households, accounts, baseline, intervention_year=15,
        secondary_changes={"rates": policy.rates, "medical_standard": 2000},
        third_changes={"intensity": 0.8}))
    specs = (
        ExperimentSpec("bench-rates", "测试：提高税率", {"rates": policy.rates}),
        ExperimentSpec("bench-medical", "测试：提高社保标准", {"medical_standard": 2000}),
    )
    measure("batch experiments (2 specs, annual)", lambda: run_experiments(
        households, accounts, baseline, specs,
        intervention_year=15, include_annual=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
