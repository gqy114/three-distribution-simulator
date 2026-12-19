"""TEST_ONLY 同样本单因素比较，输出基准路径，金额为元。"""

import json
from copy import deepcopy
from math import fsum
from pathlib import Path

from backend.requests import Comparison
from backend.simulation import simulate


def cases():
    root = Path(__file__).resolve().parents[1] / "examples"
    legacy = json.loads((root / "phase4-test.json").read_bytes())
    candidate = json.loads((root / "phase42-test.json").read_bytes())
    legacy.update(years=50, intervention_year=15)
    assert all(
        legacy[k] == candidate[k]
        for k in ("households", "accounts", "seed", "grouping", "policy")
    )
    indexed, locked, fixed = (deepcopy(candidate) for _ in range(3))
    indexed["baseline"]["candidate"]["tax_growth"] = 0.02
    locked["baseline"]["candidate"]["allow_savings_drawdown"] = False
    fixed["baseline"]["candidate"].pop("donation_base_rate")
    fixed["baseline"]["donation_yuan"] = 500
    return {
        "legacy_baseline": legacy,
        "teacher_recommended_candidate": candidate,
        "tax_indexation_experiment": indexed,
        "consumption_savings_experiment": locked,
        "donation_base_experiment": fixed,
    }


def results():
    for name, data in cases().items():
        path = simulate(*Comparison.model_validate(data).inputs())

        def total(field, path=path):
            return fsum(
                getattr(row, field) * row.household.weight
                for year in path
                for row in year.households
            )

        yield {
            "name": name,
            "status": "TEST_ONLY",
            "version": "phase4.2",
            "settings": data["baseline"],
            "wealth": fsum(r.wealth * r.household.weight for r in path[-1].households),
            "taxes": total("tax"),
            "gifts": total("donation"),
            "shortfall": fsum(
                (r.target - r.consumption) * r.household.weight
                for y in path
                for r in y.households
            )
            if "candidate" in data["baseline"]
            else None,
            "error": max(abs(y.balance_error) for y in path),
        }


if __name__ == "__main__":
    print(json.dumps(list(results()), indent=2))
