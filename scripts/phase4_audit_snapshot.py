"""Dump a canonical deterministic result snapshot from a target checkout.

Used to compare main (baseline) with a Codex optimization worktree using identical
virtual inputs and all public engine surfaces. Run each checkout in a separate
process so `backend`/`reference` come from that checkout only:

    python -B scripts/phase4_audit_snapshot.py --repo <checkout> --out <file.json>

The script uses only stdlib + target backend; no dependency on the audit branch
production modules. All data are synthetic teaching fixtures.
"""

import argparse
import dataclasses
import json
import random
import sys
from pathlib import Path


def build(repo: Path):
    sys.path.insert(0, str(repo))
    from backend.experiment_store import DonationPolicy
    from backend.experiments import ExperimentSpec, run_experiments
    from backend.grouping import GroupingConfig, build_group_history, mobility_between
    from backend.inequality import compute_inequality
    from backend.interaction_analysis import analyze_interaction
    from backend.serialization import build_comparison_payload
    from backend.simulation import (
        Accounts, HouseholdAgent, Rules, Scenario, compare, policy_path, simulate,
    )
    from backend.statistics import statistics_timeline
    from backend.timing_analysis import compare_timing
    from reference.model import GROUPS

    n, years = 50, 12
    rng = random.Random(42)
    sample = tuple(
        HouseholdAgent(
            f"h{i}", GROUPS[i % 5], i % 4 + 1, 1.0 + (i % 3) * 0.1,
            30000 * (1 + i % 5) + rng.random() * 10000,
            rng.random() * 50000, rng.random() * 200000,
            0.0 if i % 5 not in (1, 2, 3) else (0.01 if i % 2 else -0.01),
        )
        for i in range(n)
    )
    rules = Rules(
        (30000.0, 60000.0, 100000.0, 200000.0), "net", 0.02, "primary_income",
        "same_year_no_carry", "five_bracket", 1500.0, "low", "carry",
        "cash_equal_low", 0.6, "liquid_before_deduction",
    )
    baseline = Scenario(years, rules, (0.05, 0.1, 0.2, 0.3, 0.35), 1.2,
                        DonationPolicy("constant_amount", {"amount": 1500.0}))
    policy = dataclasses.replace(
        baseline, rates=(0.1, 0.15, 0.25, 0.35, 0.4), intensity=2.0,
        rules=dataclasses.replace(rules, medical_standard=2000.0),
    )
    accounts = Accounts(500.0, 800.0, 300.0)
    grouping = GroupingConfig("fixed_threshold", "annual_income", "each_snapshot",
                              thresholds=(30000.0, 60000.0, 100000.0, 200000.0),
                              tie_method="lower")
    initial_incomes = {h.id: h.labor0 for h in sample}
    base_results = simulate(sample, accounts, baseline)
    comparison = compare(sample, accounts, baseline, policy, intervention_year=4)
    policy_only = policy_path(sample, accounts, baseline, policy, intervention_year=4)
    interaction = analyze_interaction(
        sample, accounts, baseline, intervention_year=4,
        secondary_changes={"rates": policy.rates, "medical_standard": 2000.0},
        third_changes={"intensity": 2.0},
    )
    specs = (
        ExperimentSpec("tax", "tax", {"rates": policy.rates}),
        ExperimentSpec("gift", "gift", {"intensity": 2.0}),
    )
    batch = run_experiments(sample, accounts, baseline, specs, intervention_year=4,
                            include_annual=True)
    stats = statistics_timeline(sample, base_results, debt_half_width=0.02)
    history = build_group_history(sample, base_results, grouping,
                                  initial_incomes=initial_incomes)
    mobility = mobility_between(history, sample, 0, years)
    inequality = compute_inequality(base_results[-1], rates=baseline.rates,
                                    thresholds=baseline.rules.thresholds)
    payload = build_comparison_payload(sample, accounts, baseline, policy,
                                       intervention_year=4, grouping=grouping,
                                       initial_incomes=initial_incomes)
    timing = compare_timing(sample, accounts, baseline, policy, (0, 4, 8),
                            horizons=(3, 5, 8))
    # dynamic tax thresholds with equal sequence must match fixed thresholds exactly
    schedule = {y: baseline.rules.thresholds for y in range(1, years + 1)}
    sched_result = simulate(sample, accounts,
                            dataclasses.replace(baseline, tax_threshold_schedule=schedule))
    return {
        "meta": {"repo": str(repo), "n": n, "years": years,
                 "python": sys.version},
        "sample_checksum_components": [
            [h.id, h.group, h.people, h.weight, h.labor0, h.savings,
             h.fixed_assets, h.epsilon] for h in sample
        ],
        "base": [dataclasses.asdict(x) for x in base_results],
        "compare": [[dataclasses.asdict(x) for x in path] for path in comparison],
        "policy_only": [dataclasses.asdict(x) for x in policy_only],
        "interaction": dataclasses.asdict(interaction),
        "batch": [dataclasses.asdict(x) for x in batch],
        "stats": [dataclasses.asdict(x) for x in stats],
        "history": [dataclasses.asdict(x) for x in history],
        "mobility": dataclasses.asdict(mobility),
        "inequality": dataclasses.asdict(inequality),
        "payload": payload,
        "timing": dataclasses.asdict(timing),
        "schedule_equal": [dataclasses.asdict(x) for x in sched_result],
    }


def _flatten(obj, prefix=""):
    out = {}
    if isinstance(obj, dict):
        for key, value in obj.items():
            out.update(_flatten(value, f"{prefix}.{key}" if prefix else str(key)))
    elif isinstance(obj, list):
        for index, value in enumerate(obj):
            out.update(_flatten(value, f"{prefix}[{index}]"))
    else:
        out[prefix] = obj
    return out


def compare_snapshots(old_path: Path, new_path: Path):
    """Compare common fields; report numeric max abs/rel diff and schema-only changes."""
    old = _flatten(json.loads(old_path.read_text(encoding="utf-8")))
    new = _flatten(json.loads(new_path.read_text(encoding="utf-8")))
    common = sorted(set(old) & set(new))
    numeric, non_numeric_changed, numeric_changed = [], [], []
    max_abs = max_rel = 0.0
    max_abs_key = max_rel_key = None
    for key in common:
        a, b = old[key], new[key]
        is_num = (
            isinstance(a, (int, float)) and not isinstance(a, bool)
            and isinstance(b, (int, float)) and not isinstance(b, bool)
        )
        if is_num:
            numeric.append(key)
            if a != b:
                diff = abs(a - b)
                numeric_changed.append({"path": key, "old": a, "new": b})
                if diff > max_abs:
                    max_abs, max_abs_key = diff, key
                if a != 0:
                    rel = diff / abs(a)
                    if rel > max_rel:
                        max_rel, max_rel_key = rel, key
        elif a != b:
            non_numeric_changed.append({"path": key, "old_type": type(a).__name__,
                                        "old": a if isinstance(a, (str, bool, type(None))) else str(a)[:120],
                                        "new_type": type(b).__name__,
                                        "new": b if isinstance(b, (str, bool, type(None))) else str(b)[:120]})
    new_only = sorted(set(new) - set(old))
    old_only = sorted(set(old) - set(new))
    unit_changes = [x for x in non_numeric_changed
                    if x["path"].endswith((".unit", ".effectUnit", ".differenceUnit", ".valueUnit"))
                    or x["path"].endswith("units")]
    result = {
        "old": str(old_path), "new": str(new_path),
        "common_fields": len(common), "numeric_common_fields": len(numeric),
        "numeric_changed_count": len(numeric_changed),
        "max_abs_diff": max_abs, "max_abs_path": max_abs_key,
        "max_rel_diff": max_rel, "max_rel_path": max_rel_key,
        "numeric_changed_sample": numeric_changed[:20],
        "non_numeric_changed_count": len(non_numeric_changed),
        "unit_change_count": len(unit_changes),
        "unit_changes_sample": unit_changes[:20],
        "other_non_numeric_changes": [x for x in non_numeric_changed if x not in unit_changes][:20],
        "new_only_field_count": len(new_only), "new_only_sample": new_only[:40],
        "old_only_field_count": len(old_only), "old_only_sample": old_only[:20],
    }
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", default=str(Path(__file__).resolve().parents[1]))
    parser.add_argument("--out", required=True)
    parser.add_argument("--compare", nargs=2, metavar=("OLD_SNAPSHOT", "NEW_SNAPSHOT"),
                        help="compare two existing snapshot JSON files instead of building")
    args = parser.parse_args()
    if args.compare:
        result = compare_snapshots(Path(args.compare[0]).resolve(), Path(args.compare[1]).resolve())
        Path(args.out).write_text(json.dumps(result, ensure_ascii=False, allow_nan=False),
                                  encoding="utf-8")
        print("wrote", args.out, "numeric", result["numeric_common_fields"],
              "max_abs", result["max_abs_diff"], "unit_changes", result["unit_change_count"])
        return
    data = build(Path(args.repo).resolve())
    Path(args.out).write_text(json.dumps(data, ensure_ascii=False, allow_nan=False),
                              encoding="utf-8")
    print("wrote", args.out, len(json.dumps(data, ensure_ascii=False)))


if __name__ == "__main__":
    main()
