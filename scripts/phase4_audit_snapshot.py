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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", default=str(Path(__file__).resolve().parents[1]))
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    data = build(Path(args.repo).resolve())
    Path(args.out).write_text(json.dumps(data, ensure_ascii=False, allow_nan=False),
                              encoding="utf-8")
    print("wrote", args.out, len(json.dumps(data, ensure_ascii=False)))


if __name__ == "__main__":
    main()
