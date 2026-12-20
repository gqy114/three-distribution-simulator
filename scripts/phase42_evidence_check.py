"""Validate research/parameter_evidence.csv.

Checks structure and provenance hygiene, not whether a number is economically
right. UNVERIFIED rows must not carry a reference value or a source URL.
"""

import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSV = ROOT / "research" / "parameter_evidence.csv"

REQUIRED = (
    "id", "name_cn", "reference_value", "unit", "survey_year", "population",
    "source", "url", "applicable", "direct_use", "transformation",
    "evidence_grade", "teaching_candidate", "open_question", "checked_at", "status",
)
GRADES = {"A", "B", "C", "D", "E"}
STATUS = {"SOURCE_VERIFIED", "TEACHER_CONFIRMED", "TEACHER_RECOMMENDED",
          "TEAM_PROPOSAL", "UNVERIFIED"}
APPLICABLE = {"direct", "indirect", "reference_only", "no"}
ALLOWED_DOMAINS = (
    "stats.gov.cn", "mca.gov.cn", "chinatax.gov.cn", "gov.cn", "npc.gov.cn",
    "pku.edu.cn", "swufe.edu.cn", "ruc.edu.cn", "charityalliance.org.cn",
    "ubs.com", "tl.gov.cn", "kaifeng.gov.cn", "pds.gov.cn", "",
)


def main():
    if not CSV.exists():
        print("missing", CSV)
        return 1
    rows = list(csv.DictReader(CSV.open(encoding="utf-8", newline="")))
    problems = []
    seen = set()
    for line, row in enumerate(rows, start=2):
        for field in REQUIRED:
            if field not in row:
                problems.append(f"line {line}: missing column {field}")
        if not row.get("id"):
            problems.append(f"line {line}: empty id")
        elif row["id"] in seen:
            problems.append(f"line {line}: duplicate id {row['id']}")
        seen.add(row.get("id", ""))
        grade = row.get("evidence_grade", "")
        if grade not in GRADES:
            problems.append(f"line {line}: bad evidence_grade {grade!r}")
        status = row.get("status", "")
        if status not in STATUS:
            problems.append(f"line {line}: bad status {status!r}")
        if row.get("applicable") not in APPLICABLE:
            problems.append(f"line {line}: bad applicable {row.get('applicable')!r}")
        url = row.get("url", "")
        if url:
            if not url.startswith("http"):
                problems.append(f"line {line}: url must start with http")
            elif not any(domain in url for domain in ALLOWED_DOMAINS if domain):
                problems.append(f"line {line}: url domain not in allow-list: {url}")
        if status == "UNVERIFIED":
            if row.get("reference_value"):
                problems.append(f"line {line}: UNVERIFIED row has reference_value")
            if url:
                problems.append(f"line {line}: UNVERIFIED row has url")
        else:
            if not row.get("reference_value"):
                problems.append(f"line {line}: verified row without reference_value")
            if not row.get("url"):
                problems.append(f"line {line}: verified row without url")
            if not row.get("source"):
                problems.append(f"line {line}: verified row without source")
    print(f"rows={len(rows)} problems={len(problems)}")
    for item in problems:
        print(" -", item)
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
