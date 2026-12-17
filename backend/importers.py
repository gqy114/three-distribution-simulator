"""Standard-library readers for explicitly supplied initial household data."""

import csv
import json
from math import isfinite
from pathlib import Path
from typing import Any

from reference.model import GROUPS

from .formulas import initial_debt
from .simulation import HouseholdAgent


HOUSEHOLD_FIELDS = (
    "household_id", "initial_group", "people", "weight", "labor0",
    "savings", "fixed_assets", "epsilon",
)


class HouseholdDataError(ValueError):
    def __init__(self, source: str, line: int, field: str, reason: str):
        self.source = source
        self.line = line
        self.field = field
        self.reason = reason
        super().__init__(f"{source}: line {line}, field {field}: {reason}")


def _number(value: Any, source: str, line: int, field: str) -> float:
    if isinstance(value, bool):
        raise HouseholdDataError(source, line, field, "must be a finite number")
    try:
        parsed = float(value)
    except (TypeError, ValueError, OverflowError):
        raise HouseholdDataError(source, line, field, "must be a finite number") from None
    if not isfinite(parsed):
        raise HouseholdDataError(source, line, field, "must be finite")
    return parsed


def _record_to_household(
    record: dict[str, Any],
    *,
    source: str,
    line: int,
    debt_half_width: float,
) -> HouseholdAgent:
    missing = [field for field in HOUSEHOLD_FIELDS if field not in record or record[field] is None]
    if missing:
        raise HouseholdDataError(source, line, missing[0], "required field is missing")
    extra = set(record) - set(HOUSEHOLD_FIELDS)
    if extra:
        field = sorted(extra)[0]
        raise HouseholdDataError(source, line, field, "unexpected field")
    household_id = record["household_id"]
    group = record["initial_group"]
    if not isinstance(household_id, str) or not household_id.strip():
        raise HouseholdDataError(source, line, "household_id", "must be a non-empty string")
    if not isinstance(group, str) or group not in GROUPS:
        raise HouseholdDataError(source, line, "initial_group", "unknown income group")
    people_value = record["people"]
    if isinstance(people_value, bool):
        raise HouseholdDataError(source, line, "people", "must be a positive integer")
    try:
        people = int(people_value)
    except (TypeError, ValueError, OverflowError):
        raise HouseholdDataError(source, line, "people", "must be a positive integer") from None
    if str(people) != str(people_value).strip() and not (
        isinstance(people_value, int) and not isinstance(people_value, bool)
    ):
        raise HouseholdDataError(source, line, "people", "must be a positive integer")
    if people <= 0:
        raise HouseholdDataError(source, line, "people", "must be a positive integer")
    weight = _number(record["weight"], source, line, "weight")
    if weight <= 0:
        raise HouseholdDataError(source, line, "weight", "must be positive")
    values = {
        field: _number(record[field], source, line, field)
        for field in ("labor0", "savings", "fixed_assets", "epsilon")
    }
    for field in ("labor0", "savings", "fixed_assets"):
        if values[field] < 0:
            raise HouseholdDataError(source, line, field, "must be non-negative")
    if not isfinite(debt_half_width) or not 0 <= debt_half_width < 0.30:
        raise ValueError("debt_half_width must be explicitly configured in [0, 0.30)")
    try:
        household = HouseholdAgent(
            household_id, group, people, weight, values["labor0"], values["savings"],
            values["fixed_assets"], values["epsilon"],
        )
        debt = initial_debt(
            group, values["fixed_assets"], epsilon=values["epsilon"],
            half_width=debt_half_width,
        )
        if not isfinite(debt) or not isfinite(values["savings"] + values["fixed_assets"]):
            raise ValueError("initial balance sheet must remain finite")
    except ValueError as error:
        text = str(error)
        field = "epsilon" if "epsilon" in text or "perturbation" in text else "record"
        raise HouseholdDataError(source, line, field, text) from error
    return household


def _load_records(
    records: list[tuple[dict[str, Any], int]],
    *,
    source: str,
    debt_half_width: float,
    empty_line: int,
) -> tuple[HouseholdAgent, ...]:
    households = []
    seen: set[str] = set()
    for record, line in records:
        if not isinstance(record, dict):
            raise HouseholdDataError(source, line, "record", "must be an object")
        household = _record_to_household(
            record, source=source, line=line, debt_half_width=debt_half_width
        )
        if household.id in seen:
            raise HouseholdDataError(source, line, "household_id", "must be unique")
        seen.add(household.id)
        households.append(household)
    if not households:
        raise HouseholdDataError(source, empty_line, "households", "at least one row is required")
    return tuple(households)


def load_households_csv(
    path: str | Path,
    *,
    debt_half_width: float,
) -> tuple[HouseholdAgent, ...]:
    source = str(path)
    with open(path, newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        if reader.fieldnames is None:
            raise HouseholdDataError(source, 1, "header", "CSV header is missing")
        if len(reader.fieldnames) != len(set(reader.fieldnames)):
            raise HouseholdDataError(source, 1, "header", "column names must be unique")
        missing = [field for field in HOUSEHOLD_FIELDS if field not in reader.fieldnames]
        if missing:
            raise HouseholdDataError(source, 1, missing[0], "required column is missing")
        if set(reader.fieldnames) != set(HOUSEHOLD_FIELDS):
            extra = sorted(set(reader.fieldnames) - set(HOUSEHOLD_FIELDS))
            raise HouseholdDataError(source, 1, extra[0], "unexpected column")
        records = []
        for row in reader:
            line = reader.line_num
            if None in row:
                raise HouseholdDataError(source, line, "record", "unexpected extra CSV column")
            records.append((row, line))
    return _load_records(
        records, source=source, debt_half_width=debt_half_width, empty_line=2,
    )


def load_households_json(
    path: str | Path,
    *,
    debt_half_width: float,
) -> tuple[HouseholdAgent, ...]:
    source = str(path)
    with open(path, encoding="utf-8") as file:
        text = file.read()
    decoder = json.JSONDecoder()
    start = len(text) - len(text.lstrip())
    if start >= len(text) or text[start] != "[":
        raise HouseholdDataError(
            source, 1, "households", "JSON must be a top-level array of household records"
        )
    index = start + 1
    records = []
    after_comma = False
    while True:
        while index < len(text) and text[index].isspace():
            index += 1
        if index < len(text) and text[index] == "]":
            if after_comma:
                raise HouseholdDataError(
                    source, text.count("\n", 0, index) + 1, "JSON", "trailing comma is not allowed"
                )
            index += 1
            break
        line = text.count("\n", 0, index) + 1
        try:
            record, end = decoder.raw_decode(text, index)
        except json.JSONDecodeError as error:
            raise HouseholdDataError(source, error.lineno, "JSON", error.msg) from error
        records.append((record, line))
        index = end
        after_comma = False
        while index < len(text) and text[index].isspace():
            index += 1
        if index < len(text) and text[index] == ",":
            index += 1
            after_comma = True
            continue
        if index < len(text) and text[index] == "]":
            index += 1
            break
        raise HouseholdDataError(source, text.count("\n", 0, index) + 1, "JSON", "expected ',' or ']'")
    if text[index:].strip():
        raise HouseholdDataError(source, text.count("\n", 0, index) + 1, "JSON", "unexpected trailing content")
    return _load_records(
        records, source=source, debt_half_width=debt_half_width, empty_line=1
    )
