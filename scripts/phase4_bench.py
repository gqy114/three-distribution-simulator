"""Synthetic benchmark. Run from repo root with python -B -m scripts.phase4_bench."""

import argparse
import json
import platform
import random
import statistics
import subprocess
import sys
import time
from dataclasses import replace

from backend.experiments import ExperimentSpec, run_experiments
from backend.grouping import GroupingConfig
from backend.interaction_analysis import analyze_interaction
from backend.serialization import serialize_comparison
from backend.simulation import (
    Accounts,
    HouseholdAgent,
    Rules,
    Scenario,
    compare,
    simulate,
)
from backend.statistics import statistics_timeline
from reference.model import GROUPS


def fixture(n, years):
    rng = random.Random(42)
    sample = tuple(
        HouseholdAgent(
            str(i),
            GROUPS[i % 5],
            i % 4 + 1,
            1.0,
            30000 * (1 + i % 5) + rng.random() * 10000,
            rng.random() * 50000,
            rng.random() * 200000,
            0.0,
        )
        for i in range(n)
    )
    rules = Rules(
        (30000, 60000, 100000, 200000),
        "net",
        0,
        "primary_income",
        "same_year_no_carry",
        "five_bracket",
        1500,
        "low",
        "carry",
        "cash_equal_low",
        0.6,
        "liquid_before_deduction",
    )
    base = Scenario(years, rules, (0.05, 0.1, 0.2, 0.3, 0.35), 1.0, lambda h, t: 500.0)
    return sample, Accounts(0, 0, 0), base


def jobs(n, years, name, candidate=False):
    h, a, b = fixture(n, years)
    if candidate:
        from scripts.phase42_experiments import cases
        from backend.requests import Settings

        b = Settings.model_validate(
            cases()["teacher_recommended_candidate"]["baseline"]
        ).scenario(years, h)
    p = replace(b, intensity=2.0)
    k = {"intervention_year": years * 3 // 10}
    g = GroupingConfig("fixed_initial", "annual_income", "each_snapshot")
    secondary = {"rates": (0.05, 0.1, 0.2, 0.3, 0.4)}
    third = {"intensity": 2.0}
    specs = [ExperimentSpec("2", "tax", secondary), ExperimentSpec("3", "gift", third)]
    if name == "stats":
        path = simulate(h, a, b)
        return lambda: statistics_timeline(h, path, debt_half_width=0)
    return {
        "single": lambda: simulate(h, a, b),
        "compare": lambda: compare(h, a, b, p, **k),
        "interaction": lambda: analyze_interaction(
            h, a, b, secondary_changes=secondary, third_changes=third, **k
        ),
        "batch": lambda: run_experiments(h, a, b, specs, **k),
        "json": lambda: serialize_comparison(h, a, b, p, grouping=g, **k),
    }[name]


def peak():
    if sys.platform != "win32":
        import resource

        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (
            1048576 if sys.platform == "darwin" else 1024
        )
    import ctypes as c

    # PROCESS_MEMORY_COUNTERS on 64-bit Windows, first two DWORDs occupy one slot.
    if c.sizeof(c.c_size_t) != 8:
        raise OSError("64-bit Windows required")
    counters = (c.c_size_t * 10)()
    if not c.windll.psapi.GetProcessMemoryInfo(
        c.c_void_p(-1), c.byref(counters), c.sizeof(counters)
    ):
        raise OSError("memory counters")
    return counters[1] / 1048576


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--sizes", default="100,500,1000,3000")
    parser.add_argument("--years", default="1,10,30,50")
    parser.add_argument("--jobs", default="single,compare,interaction,batch,stats,json")
    parser.add_argument("--repeat", type=int, default=3)
    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--candidate", action="store_true")
    args = parser.parse_args()
    if args.worker:
        job = jobs(int(args.sizes), int(args.years), args.jobs, args.candidate)
        times = []
        for _ in range(args.repeat):
            start = time.perf_counter()
            result = job()
            times.append(time.perf_counter() - start)
            del result
        print(json.dumps([round(statistics.median(times), 5), round(peak(), 2)]))
    else:
        print(
            platform.python_version(),
            platform.platform(),
            platform.processor(),
            flush=True,
        )
        for n in args.sizes.split(","):
            for y in args.years.split(","):
                for j in args.jobs.split(","):

                    def run(count, n=n, y=y, j=j):
                        return json.loads(
                            subprocess.check_output(
                                [
                                    sys.executable,
                                    "-B",
                                    "-m",
                                    "scripts.phase4_bench",
                                    "--worker",
                                    *(["--candidate"] if args.candidate else []),
                                    "--sizes",
                                    n,
                                    "--years",
                                    y,
                                    "--jobs",
                                    j,
                                    "--repeat",
                                    str(count),
                                ]
                            )
                        )

                    print(
                        n, y, j, args.repeat, run(args.repeat)[0], run(1)[1], flush=True
                    )
