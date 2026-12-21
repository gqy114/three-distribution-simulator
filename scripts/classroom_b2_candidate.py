"""Export one Phase 5.4A comparison without a private research workspace."""

import argparse
import json
from hashlib import sha256

from backend.presets import B2, payload, template

TOP = [0.05, 0.1, 0.2, 0.3, 0.4]
POLICIES = {
    "base": {},
    "top": {"rates": TOP},
    "gift": {"intensity": 2},
    "secondary": {"rates": TOP, "medical_standard": 3000},
    "joint": {"rates": TOP, "medical_standard": 3000, "intensity": 2},
}


def generate(name):
    template(B2)  # verify ordered sample before export
    data = payload(B2)
    data = {
        "years": data["years"],
        "seed": data["seed"],
        "households": data["households"],
        **data,
    }
    data["policy"] = POLICIES[name]
    return json.dumps(data, allow_nan=False, separators=(",", ":")).encode()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=POLICIES)
    parser.add_argument("output")
    args = parser.parse_args()
    raw = generate(args.case)
    with open(args.output, "xb") as stream:
        stream.write(raw)
    print(sha256(raw).hexdigest())
