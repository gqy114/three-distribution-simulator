"""生成确定性的前端集成请求。仅用于测试，不代表正式参数。"""

import argparse
import json
from pathlib import Path

from scripts.phase421_bench import payload

CASES = ("classroom", "zero", "empty", "unchanged", "tax", "gift", "timing", "invalid")
ROOT = Path(__file__).resolve().parents[1]


def make(case, size=5, years=4, level="summary"):
    if case not in CASES or not 5 <= size <= 5000 or not 1 <= years <= 50:
        raise ValueError("请选择有效样例、5 至 5000 户和 1 至 50 年")
    data = payload(ROOT, size, years, True)
    data.update(output_level=level, seed=42)
    if case == "zero":
        for h in data["households"]:
            h.update(savings=0, fixed_assets=0)
    elif case == "empty":
        data["households"] = [h for h in data["households"] if h["group"] != "low"]
    elif case == "unchanged":
        data["policy"] = {}
    elif case == "tax":
        data["policy"] = {"rates": [0.06, 0.11, 0.21, 0.31, 0.36]}
    elif case == "gift":
        data["policy"] = {"intensity": 0.5}
    elif case == "timing":
        data["intervention_year"] = years - 1
    elif case == "invalid":
        data["policy"] = {"intensity": -1}
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=CASES)
    parser.add_argument("--size", type=int, default=5)
    parser.add_argument("--years", type=int, default=4)
    parser.add_argument("--level", choices=["summary", "full"], default="summary")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    data = make(args.case, args.size, args.years, args.level)
    with args.out.open("x", encoding="utf8") as dst:
        json.dump(data, dst, allow_nan=False)
