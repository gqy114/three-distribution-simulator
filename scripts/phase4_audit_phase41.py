"""Run the independent audit suites against an arbitrary checkout.

Usage:
    <venv-python> -B scripts/phase4_audit_phase41.py --repo <checkout> [--out result.json]

The runner is deliberately explicit about versions:
- Phase 4.1 target: base audit tests must be ordinary passes; Phase 4.1 tests must
  actually run (zero skips). Open issues marked expectedFailure are reported.
- Legacy target (main or b904823): the four historical base tests remain expected
  failures and the Phase 4.1 module is explicitly skipped because its API
  dependencies/features do not exist. No test is deleted or silently skipped.
"""

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE_TEST = ROOT / "tests" / "test_phase4_audit.py"
PHASE41_TEST = ROOT / "tests" / "test_phase4_audit_phase41.py"

SUMMARY = re.compile(
    r"Ran (?P<run>\d+) tests? in [\d.]+s\n\n"
    r"(?P<status>OK|FAILED)(?: \((?P<notes>[^)]*)\))?",
    re.S,
)


def detect_phase41(python, repo, env):
    code = (
        "import dataclasses, json\n"
        "try:\n"
        " from backend.simulation import AnnualResult\n"
        " from backend.requests import Run\n"
        " fields={f.name for f in dataclasses.fields(AnnualResult)}\n"
        " phase41 = {'opening_sample','opening_accounts','applied_rules'} <= fields and 'output_level' in Run.model_fields\n"
        " phase412 = phase41 and 'donor_bases' in fields\n"
        " print(int(phase412), int(phase41))\n"
        "except Exception:\n"
        " print(0, 0)\n"
    )
    completed = subprocess.run([python, "-B", "-c", code], cwd=repo, env=env,
                               capture_output=True, text=True)
    parts = completed.stdout.strip().splitlines()[-1:]
    if not parts:
        return False, False
    nums = parts[0].split()
    return (len(nums) > 0 and nums[0] == "1", len(nums) > 1 and nums[1] == "1")


def parse(output):
    match = SUMMARY.search(output)
    if not match:
        return {"ran": None, "status": "NO_SUMMARY", "expected_failures": 0,
                "skipped": 0, "unexpected_successes": 0}
    notes = match.group("notes") or ""
    def number(label):
        found = re.search(label + r"=(\d+)", notes)
        return int(found.group(1)) if found else 0
    return {
        "ran": int(match.group("run")),
        "status": match.group("status"),
        "expected_failures": number("expected failures"),
        "unexpected_successes": number("unexpected successes"),
        "skipped": number("skipped"),
        "notes": notes,
    }


def run_suite(python, repo, env, path):
    completed = subprocess.run([python, "-B", str(path)], cwd=repo, env=env,
                               capture_output=True, text=True)
    output = (completed.stdout or "") + (completed.stderr or "")
    record = parse(output)
    record["exit"] = completed.returncode
    record["tail"] = "\n".join(output.strip().splitlines()[-12:])
    return record


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", required=True)
    parser.add_argument("--python", default=sys.executable)
    parser.add_argument("--out")
    args = parser.parse_args()
    repo = Path(args.repo).resolve()
    env = dict(os.environ)
    env["PYTHONPATH"] = str(repo)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    tmp = tempfile.mkdtemp(prefix="phase41-audit-")
    env.setdefault("TEMP", tmp)
    env.setdefault("TMP", tmp)
    env.setdefault("TMPDIR", tmp)
    phase412, phase41 = detect_phase41(args.python, str(repo), env)
    base = run_suite(args.python, str(repo), env, BASE_TEST)
    phase = run_suite(args.python, str(repo), env, PHASE41_TEST)
    if phase412:
        ok = (
            base["status"] == "OK" and base["expected_failures"] == 0
            and base["unexpected_successes"] == 0
            and phase["ran"] == 14 and phase["status"] == "OK"
            and phase["expected_failures"] == 0
            and phase["skipped"] == 0 and phase["unexpected_successes"] == 0
        )
        summary = {
            "repo": str(repo), "phase": "phase4.1.2", "ok": ok,
            "base": base, "phase41": phase,
            "open_findings_as_expected_failures": phase["expected_failures"],
            "note": "11db25a+: all P41-01/02/03 regressions are ordinary passes; zero skips allowed.",
        }
    elif phase41:
        # Intermediate fe1751b: original four counterexamples stay expected failures;
        # only the new cross-output cache test is explicitly skipped.
        ok = (
            base["status"] == "OK" and base["expected_failures"] == 0
            and base["unexpected_successes"] == 0
            and phase["ran"] == 14 and phase["status"] == "OK"
            and phase["expected_failures"] == 4
            and phase["skipped"] == 1 and phase["unexpected_successes"] == 0
        )
        summary = {
            "repo": str(repo), "phase": "phase4.1.1", "ok": ok,
            "base": base, "phase41": phase,
            "open_findings_as_expected_failures": phase["expected_failures"],
            "note": "fe1751b legacy Phase 4.1: four P41 counterexamples still reproduce; 11db25a cache test explicitly skipped.",
        }
    else:
        ok = (
            base["status"] == "OK" and base["expected_failures"] == 4
            and base["unexpected_successes"] == 0
            and phase["skipped"] == phase["ran"] and phase["ran"] >= 1
        )
        summary = {
            "repo": str(repo), "phase": "legacy", "ok": ok,
            "base": base, "phase41": phase,
            "note": "Legacy backend: four historical counterexamples stay expected failures; Phase 4.1 suite is explicitly skipped.",
        }
    text = json.dumps(summary, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
