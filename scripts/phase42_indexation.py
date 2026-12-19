"""Independent Phase 4.2 sensitivity: bracket creep and group drift.

Pure standard-library model; does NOT import backend/reference. It is a
teaching sensitivity exercise, not a production parameter set.

Population: lognormal income calibrated to NBS 2024 national median 34,707 and
mean 41,314 (mean/median = 1.1904 -> sigma = 0.5905). Tax schedule: teacher
recommended 5/10/20/30/35% with taxable income = max(0, labour - exemption),
thresholds 36k/144k/300k/420k. Current personal income tax rates/thresholds are
used only as a reference; the five rates are the teacher's teaching schedule.
"""

import json
import math
import random
import statistics
from pathlib import Path

YEARS = 50
GROWTH = 0.05
MEDIAN0 = 34707.0
MEAN0 = 41314.0
EXEMPTION0 = 60000.0
THRESHOLDS0 = (36000.0, 144000.0, 300000.0, 420000.0)
RATES = (0.05, 0.10, 0.20, 0.30, 0.35)
# Teacher's group shares (midpoints of the confirmed ranges): 17.5/27.5/30/17.5/7.5
GROUP_SHARES = (0.175, 0.275, 0.30, 0.175, 0.075)


def lognormal_sample(n=20000, seed=42):
    """Calibrate sigma from mean/median; draw incomes with fixed seed."""
    sigma = math.sqrt(2.0 * math.log(MEAN0 / MEDIAN0))
    mu = math.log(MEDIAN0)
    rng = random.Random(seed)
    return sorted(math.exp(rng.gauss(mu, sigma)) for _ in range(n))


def tax(labour, exemption, thresholds, rates=RATES):
    base = max(0.0, labour - exemption)
    total = 0.0
    lower = 0.0
    for index, rate in enumerate(rates):
        upper = base if index == len(rates) - 1 else min(base, thresholds[index])
        if upper > lower:
            total += rate * (upper - lower)
        if index < len(rates) - 1:
            lower = thresholds[index]
    return total


def gini(values):
    values = sorted(values)
    n = len(values)
    total = sum(values)
    if total <= 0:
        return None
    cumulative = 0.0
    weighted = 0.0
    for i, value in enumerate(values, start=1):
        cumulative += value
        weighted += i * value
    return (2.0 * weighted) / (n * total) - (n + 1.0) / n


def quantile(sorted_values, q):
    if not sorted_values:
        return 0.0
    index = min(len(sorted_values) - 1, max(0, int(round(q * (len(sorted_values) - 1)))))
    return sorted_values[index]


def group_cutoffs(incomes):
    cumulative = 0.0
    cutoffs = []
    for share in GROUP_SHARES[:-1]:
        cumulative += share
        cutoffs.append(quantile(incomes, cumulative))
    return tuple(cutoffs)


def group_of(income, cutoffs):
    for index, cutoff in enumerate(cutoffs):
        if income < cutoff:
            return index
    return len(cutoffs)


def scenario(name, tax_index, exemption_index, group_index, incomes):
    cutoffs0 = group_cutoffs(incomes)
    rows = []
    group_counts = [0] * 5
    for year in range(YEARS + 1):
        factor = (1.0 + GROWTH) ** year
        tax_factor = (1.0 + tax_index) ** year
        exemption_factor = (1.0 + exemption_index) ** year
        group_factor = (1.0 + group_index) ** year
        thresholds = tuple(value * tax_factor for value in THRESHOLDS0)
        exemption = EXEMPTION0 * exemption_factor
        cutoffs = tuple(value * group_factor for value in cutoffs0)
        taxes = []
        post = []
        top = 0
        group_counts = [0] * 5
        for income0 in incomes:
            labour = income0 * factor
            paid = tax(labour, exemption, thresholds)
            taxes.append(paid)
            post.append(labour - paid)
            if labour > exemption and max(0.0, labour - exemption) > thresholds[-1]:
                top += 1
            group_counts[group_of(labour, cutoffs)] += 1
        if year in (0, 5, 10, 20, 30, 50):
            n = len(incomes)
            rows.append({
                "year": year,
                "mean_labour": statistics.fmean(income0 * factor for income0 in incomes),
                "mean_tax": statistics.fmean(taxes),
                "average_tax_rate": statistics.fmean(taxes) / statistics.fmean(
                    income0 * factor for income0 in incomes),
                "top_bracket_share": top / n,
                "group_shares": [count / n for count in group_counts],
                "gini_posttax": gini(post),
                "threshold_top_over_median": thresholds[-1] / statistics.median(
                    income0 * factor for income0 in incomes),
                "exemption_over_median": exemption / statistics.median(
                    income0 * factor for income0 in incomes),
            })
    return {"scenario": name, "tax_index": tax_index, "exemption_index": exemption_index,
            "group_index": group_index, "rows": rows}


def main():
    incomes = lognormal_sample()
    scenarios = [
        scenario("fixed_nominal", 0.0, 0.0, 0.0, incomes),
        scenario("index_2pct", 0.02, 0.02, 0.02, incomes),
        scenario("index_3pct", 0.03, 0.03, 0.03, incomes),
        scenario("index_5pct", 0.05, 0.05, 0.05, incomes),
        scenario("tax_fixed_group_5pct", 0.0, 0.0, 0.05, incomes),
        scenario("tax_2pct_group_5pct", 0.02, 0.02, 0.05, incomes),
    ]
    result = {
        "assumptions": {
            "years": YEARS,
            "nominal_labour_growth": GROWTH,
            "median0": MEDIAN0,
            "mean0": MEAN0,
            "exemption0": EXEMPTION0,
            "thresholds0": THRESHOLDS0,
            "rates": RATES,
            "group_shares": GROUP_SHARES,
            "sample": "lognormal, 20000 households, seed 42; synthetic teaching sample",
            "note": "5% is nominal growth; 2%/3%/5% are indexation sensitivity rates, not confirmed parameters.",
        },
        "scenarios": scenarios,
    }
    out = Path(__file__).resolve().parents[1] / "docs" / "phase42-indexation-results.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote", out)
    for item in scenarios:
        print(item["scenario"])
        for row in item["rows"]:
            print(" y%-2d tax%%=%.3f top=%.3f groups=%s gini=%.3f" % (
                row["year"], row["average_tax_rate"], row["top_bracket_share"],
                ",".join("%.2f" % x for x in row["group_shares"]), row["gini_posttax"]))


if __name__ == "__main__":
    main()
