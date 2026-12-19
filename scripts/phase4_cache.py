"""Measure the application-level baseline cache including canonicalization, no HTTP."""

import json
from dataclasses import asdict
from pathlib import Path
from statistics import median
from time import perf_counter

from backend.requests import Run
from backend.service import Baselines
from scripts.phase4_bench import fixture, peak


def main():
    data = json.loads(Path("examples/phase4-test.json").read_text())
    del data["intervention_year"], data["policy"]
    data.update(years=50, households=[asdict(h) for h in fixture(3000, 50)[0]])
    cache = Baselines()
    for enabled in (False, True, True):
        req = Run(**data, cache=enabled)
        inputs = req.inputs()
        times = []
        for _ in range(3 if cache.paths else 1):
            start = perf_counter()
            path, status = cache.get(req, *inputs)
            times.append(perf_counter() - start)
            del path
        print(status, len(times), median(times), peak(), flush=True)


if __name__ == "__main__":
    main()
