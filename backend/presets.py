"""Versioned synthetic classroom inputs. No client-controlled filesystem paths."""

import csv
import json
import random
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from typing import Literal

from pydantic import Field

from reference.model import GROUPS

from .experiment_store import sample_checksum
from .requests import (
    INTENSITY_HELP,
    Changes,
    Comparison,
    Five,
    Four,
    Input,
    Money,
    Year,
)
from .simulation import Accounts as OpeningAccounts

B2 = "classroom_b2_candidate"
VERSION = "5.4A-1"
SIZES = {B2: 3000, "classroom": 3000, "classroom_1000": 1000, "classroom_5000": 5000}
EXPECTED = "e693f2137d2c950bd3cd6f15d178621cf76c6c9cf4a0e8030c0a1436c8c9f315"


class Policy(Input):
    intensity: Money | None = Field(None, description=INTENSITY_HELP)
    rates: Five | None = None
    thresholds: Four | None = None
    medical_standard: Money | None = None


class PresetRequest(Input):
    preset_id: str
    preset_version: str
    years: Year = 50
    intervention_year: Year = 15
    policy: Policy = Field(default_factory=Policy)
    output_level: Literal["summary", "full"] = "summary"
    cache: bool = False


class Expanded(Comparison):
    # Internal only. Household agents are frozen. Never merge client data into settings.
    _identity: tuple
    _sample: tuple

    def inputs(self):
        return (
            self._sample,
            OpeningAccounts(**self.accounts.model_dump()),
            self.baseline.scenario(self.years, self._sample),
        )


def payload(key):
    size = SIZES[key]
    body = json.loads(Path(__file__).with_name("b2.json").read_bytes())
    if key == B2:
        with Path(__file__).with_name("b2.csv").open(newline="") as fp:
            rows = [
                (g, int(p), float(labor), float(s), float(f))
                for g, p, labor, s, f in csv.reader(fp)
            ]
    else:
        # Same draw order as scripts.phase4_bench.fixture; tested against that fixture.
        rng = random.Random(42)
        rows = [
            (
                GROUPS[i % 5],
                i % 4 + 1,
                30000 * (1 + i % 5) + rng.random() * 10000,
                rng.random() * 50000,
                rng.random() * 200000,
            )
            for i in range(size)
        ]
        c = body["baseline"]["candidate"]
        del c["tax_growth"]
        c["exemption_growth"] = 0
    body["households"] = [
        {
            "id": str(i),
            "group": g,
            "people": p,
            "weight": 1.0,
            "labor0": labor,
            "savings": s,
            "fixed_assets": f,
            "epsilon": 0.0,
        }
        for i, (g, p, labor, s, f) in enumerate(rows)
    ]
    return body


@lru_cache(maxsize=4)
def template(key):
    request = Expanded.model_validate(payload(key))
    sample, accounts, _ = Comparison.inputs(request)
    if key == B2 and sha256(repr(sample).encode()).hexdigest() != EXPECTED:
        raise RuntimeError("B2 样本与课堂试用版本不符")
    request._sample = sample
    request._identity = (key, VERSION, sample_checksum(sample, accounts))
    return request


def expand_request(body):
    return template(body.preset_id).model_copy(
        update={
            "policy": Changes.model_validate(
                body.policy.model_dump(exclude_unset=True)
            ),
            "years": body.years,
            "intervention_year": body.intervention_year,
            "output_level": body.output_level,
            "cache": body.cache,
        }
    )


def catalog():
    items = []
    for key, size in SIZES.items():
        t = template(key)
        items.append(
            {
                "preset_id": key,
                "preset_version": VERSION,
                "household_count": size,
                "sample_count": len(t.households),
                "population_count": sum(h.people for h in t.households),
                "years": t.years,
                "display_name": "B2 课堂试用候选"
                if key == B2
                else f"工程测试 {size} 户",
                "description": "合成家庭，固定初始组，非正式经济默认值",
                "status": "candidate" if key == B2 else "test_only",
                "synthetic": True,
                "teacher_confirmed": False,
                "sample_hash": t._identity[2],
                "supported_parameters": list(Policy.model_fields),
                "parameter_units": {
                    "intensity": "multiplier",
                    "rates": "fraction",
                    "thresholds": "CNY/year",
                    "medical_standard": "CNY/household/year",
                },
                "recommended_ranges": {"intensity": {"min": 0, "max": 2, "step": 0.1}},
                "baseline": t.baseline.model_dump(exclude_none=True),
            }
        )
    return items
