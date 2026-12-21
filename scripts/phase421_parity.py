"""逐字段核对历史数值。传入 7183195 工作树，可附带 DSH 快照对。"""

import json
import subprocess
import sys
from pathlib import Path

from phase421_bench import payload


def probe():
    root = Path.cwd()
    sys.path.insert(0, str(root))
    from backend.candidate import property_income
    from backend.requests import Batch, Comparison, Interaction
    from backend.service import Baselines, calculate

    out = {"negative": [property_income(0, 0, 100, x) for x in ("net", "net_wealth")]}
    for case in (
        "legacy",
        "candidate",
        "full",
        "floor",
        "short",
        "no_low",
        "cross",
        "interaction",
        "batch",
        "schedule",
        "threshold",
    ):
        d = payload(root, 100, 6, case != "legacy")
        d["output_level"] = "full" if case == "full" else "summary"
        b = d["baseline"]
        c = b.get("candidate", {})
        for i, h in enumerate(d["households"]):
            h["weight"] = (i % 7 + 1) / 3
            if case == "no_low" and h["group"] == "low":
                h["group"] = "mid"
            if case == "short":
                h["labor0"] = 10
            if case == "cross" and h["group"] == "high":
                h["labor0"] = 550000
        if case == "cross":
            c["donation_base_rate"] = 0.75
        if case == "floor":
            c.update(minimum_consumption=200000, priority="basic_first")
        if case == "schedule":
            c.update(tax_growth=0.03, exemption_growth=0.02)
        if case == "threshold":
            d["grouping"].update(
                mode="fixed_threshold",
                tie_method="upper",
                thresholds=[50000, 85000, 120000, 160000],
            )
            d["initial_incomes"] = {h["id"]: h["labor0"] for h in d["households"]}
        if case == "full":
            d["track"] = [d["households"][-1]["id"]]
        cls = Comparison
        if case == "interaction":
            cls = Interaction
            d.update(
                third=d.pop("policy"), secondary={"rates": [0.05, 0.1, 0.2, 0.3, 0.4]}
            )
        if case == "batch":
            cls = Batch
            d.update(experiments=[dict(id="gift", changes=d.pop("policy"))])
        res = calculate(cls.model_validate(d), Baselines())
        out[case] = {
            k: v for k, v in res.items() if k not in ("metadata", "capabilities")
        }
    print(json.dumps(out, allow_nan=False))


def compare(a, b):
    stats = dict(numbers=0, maxAbsolute=0, maxRelative=0)

    def walk(x, y, path):
        if isinstance(x, dict):
            for k in x:
                walk(x[k], y[k], path + "/" + k)
        elif isinstance(x, list):
            for i, (u, v) in enumerate(zip(x, y, strict=True)):
                walk(u, v, path + "/" + str(i))
        elif type(x) in (int, float):
            assert type(y) in (int, float), path
            delta = abs(x - y)
            stats["numbers"] += 1
            stats["maxAbsolute"] = max(stats["maxAbsolute"], delta)
            stats["maxRelative"] = max(
                stats["maxRelative"], delta / max(abs(x), abs(y)) if delta else 0
            )
            assert not delta, (path, x, y)
        else:
            assert x == y, (path, x, y)

    walk(a, b, "")
    return stats


if __name__ == "__main__":
    if sys.argv[1] == "--probe":
        probe()
    else:

        def run(folder):
            return json.loads(
                subprocess.check_output(
                    [sys.executable, "-B", str(Path(__file__).resolve()), "--probe"],
                    cwd=folder,
                )
            )

        a, b = run(sys.argv[1]), run(".")
        report = {k: compare(v, b[k]) for k, v in a.items()}
        for old in sys.argv[2:-1]:
            x, y = [json.loads(Path(p).read_bytes()) for p in (old, sys.argv[-1])]
            for d in (x, y):
                d["meta"].pop("repo")
            report[Path(old).stem] = compare(x, y)
        print(json.dumps(report, indent=2))
