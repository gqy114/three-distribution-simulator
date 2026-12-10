"""Reference kernel for the Three Distribution Simulator (P1, P2, P4).

This module is a **specification oracle**, not the production engine. It encodes
only rules already fixed by confirmed documents:

* five-bracket progressive tax and cross-bracket donation deduction (P1);
* the eight per-household debt boundary fixtures (P1);
* slider validation for the adjustable marginal rates (P1);
* year-end accounting reconciliation for cash / charity / institutional-payment
  paths, including the three in-kind conventions (P2);
* deterministic seed and tolerance for a reproducible report (P4).

Unconfirmed policy choices are explicit parameters. No default in this file is a
project decision, and this module does not select the production stack.
"""

from __future__ import annotations

import json
import math
import platform
import random
from dataclasses import dataclass
from typing import Sequence

# --------------------------------------------------------------------------
# Configuration (review harness only; not project parameters)
# --------------------------------------------------------------------------
SEED = 20261209
TOL_EXACT = 1e-9
TOL_AGG = 1e-6

# Confirmed structure: five brackets, 5/10/20/30/35 %, +-5 pp, strictly increasing.
DEFAULT_RATES = (0.05, 0.10, 0.20, 0.30, 0.35)

# The document's boundary check uses dimensionless 10/20/30/40 thresholds.
# They are explicitly "not parameters"; keep them only for the tax unit tests.
DOC_TEST_THRESHOLDS = (10.0, 20.0, 30.0, 40.0)

# Plausible yuan/household/year thresholds used only to make the accounting
# harness comparable in magnitude. These are illustrative, not a decision.
ILLUSTRATIVE_THRESHOLDS = (30000.0, 60000.0, 100000.0, 200000.0)

RATE_STEP = 0.01
RATE_BAND = 0.05
MAX_RATE = 0.40

GROUPS = ("low", "lower_mid", "mid", "upper_mid", "high")
DEBT_ELIGIBLE = ("lower_mid", "mid", "upper_mid")


def _finite(value: float) -> bool:
    return isinstance(value, (int, float)) and math.isfinite(float(value))


# --------------------------------------------------------------------------
# P1: tax, debt, slider
# --------------------------------------------------------------------------
def validate_group(group: str) -> str:
    if group not in GROUPS:
        raise ValueError(f"unknown group: {group!r}")
    return group


def validate_thresholds(thresholds: Sequence[float]) -> tuple[float, ...]:
    if len(thresholds) != 4:
        raise ValueError("exactly four thresholds are required")
    out = tuple(float(b) for b in thresholds)
    previous = 0.0
    for b in out:
        if not _finite(b) or b <= previous:
            raise ValueError("thresholds must be strictly increasing and positive")
        previous = b
    return out


def validate_rates(rates: Sequence[float], max_rate: float = MAX_RATE) -> tuple[float, ...]:
    if len(rates) != 5:
        raise ValueError("exactly five marginal rates are required")
    out = tuple(float(r) for r in rates)
    for r in out:
        if not _finite(r) or r < 0.0 or r > max_rate:
            raise ValueError("rates must lie in [0, max_rate]")
    for left, right in zip(out, out[1:]):
        if not left < right:
            raise ValueError("rates must be strictly increasing")
    return out


def tax(
    x: float,
    rates: Sequence[float] = DEFAULT_RATES,
    thresholds: Sequence[float] = DOC_TEST_THRESHOLDS,
) -> float:
    """Five-bracket progressive tax, exactly as written in the document."""
    if not _finite(x) or x < 0.0:
        raise ValueError("taxable base must be finite and non-negative")
    rates = validate_rates(rates)
    b = validate_thresholds(thresholds)
    total = 0.0
    lower = 0.0
    for j in range(5):
        upper = x if j == 4 else min(x, b[j])
        if upper > lower:
            total += rates[j] * (upper - lower)
        if j < 4:
            lower = b[j]
    return total


def tax_saving(
    x_before: float,
    donation: float,
    rates: Sequence[float] = DEFAULT_RATES,
    thresholds: Sequence[float] = DOC_TEST_THRESHOLDS,
) -> float:
    """Pre-tax deduction saving: T(X) - T([X - d]_+)."""
    if not _finite(x_before) or x_before < 0.0:
        raise ValueError("X must be finite and non-negative")
    if not _finite(donation) or donation < 0.0:
        raise ValueError("donation must be finite and non-negative")
    return tax(x_before, rates, thresholds) - tax(
        max(x_before - donation, 0.0), rates, thresholds
    )


def debt_for(
    group: str,
    fixed_assets: float,
    ratio: float = 0.30,
    epsilon: float = 0.0,
    delta: float | None = None,
) -> float:
    """Per-household initial debt: B = (ratio + epsilon) * F for the middle three."""
    validate_group(group)
    if not _finite(fixed_assets) or fixed_assets < 0.0:
        raise ValueError("fixed assets must be finite and non-negative")
    if not _finite(ratio) or not 0.0 < ratio < 1.0:
        raise ValueError("ratio must lie strictly between 0 and 1")
    if not _finite(epsilon):
        raise ValueError("epsilon must be finite")
    if delta is None:
        if abs(epsilon) > TOL_EXACT:
            raise ValueError("epsilon requires an explicit delta")
    else:
        if not _finite(delta) or not 0.0 < delta < ratio:
            raise ValueError("delta must lie strictly between 0 and ratio")
        if abs(epsilon) > delta + TOL_EXACT:
            raise ValueError("epsilon outside the approved band")
    if group not in DEBT_ELIGIBLE or fixed_assets == 0.0:
        if abs(epsilon) > TOL_EXACT:
            raise ValueError("ineligible households must have epsilon = 0")
        return 0.0
    qualified = ratio + epsilon
    if not 0.0 < qualified < 1.0:
        raise ValueError("qualified ratio must lie strictly between 0 and 1")
    return qualified * fixed_assets


def balance_sheet(savings: float, fixed_assets: float, debt: float) -> tuple[float, float]:
    """Return (total assets, net wealth) after validating non-negative stocks."""
    for value in (savings, fixed_assets, debt):
        if not _finite(value) or value < 0.0:
            raise ValueError("balance-sheet stocks must be finite and non-negative")
    assets = savings + fixed_assets
    return assets, assets - debt


def adjust_rates(base: Sequence[float], deltas: Sequence[float]) -> tuple[float, ...]:
    """Apply +-5 pp in 1 pp steps and reject non-increasing combinations."""
    base = validate_rates(base)
    if len(deltas) != 5:
        raise ValueError("exactly five deltas are required")
    adjusted = []
    for rate, delta in zip(base, deltas):
        if not _finite(delta) or abs(delta) > RATE_BAND + TOL_EXACT:
            raise ValueError("delta outside +-5 percentage points")
        steps = delta / RATE_STEP
        if abs(steps - round(steps)) > 1e-6:
            raise ValueError("delta must be a multiple of one percentage point")
        adjusted.append(round(rate + float(delta), 10))
    return validate_rates(adjusted)


# --------------------------------------------------------------------------
# P2: year-end accounting reconciliation
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class Household:
    group: str
    income: float          # Y, annual flow
    savings: float         # S, start-of-year liquid stock
    wealth: float          # W, start-of-year net wealth

    def __post_init__(self) -> None:
        validate_group(self.group)
        if not _finite(self.income) or self.income < 0.0:
            raise ValueError("income must be finite and non-negative")
        if not _finite(self.savings) or self.savings < 0.0:
            raise ValueError("savings must be finite and non-negative")
        if not _finite(self.wealth):
            raise ValueError("wealth must be finite")


@dataclass(frozen=True)
class Accounts:
    U: float = 0.0   # social-security / medical special fund
    G: float = 0.0   # other government balance
    K: float = 0.0   # charity balance


@dataclass(frozen=True)
class YearPolicy:
    rates: Sequence[float] = DEFAULT_RATES
    thresholds: Sequence[float] = ILLUSTRATIVE_THRESHOLDS
    q_gov: float = 0.10
    ssm_standard: float = 1500.0
    lam: float = 0.0
    base_donation: float = 0.0
    consumption_rate: float = 0.7
    charity_path: str = "defer"          # defer | direct
    institutional_m: float = 0.0
    external_charity: float = 0.0        # e: payments outside the household sector
    convention: str = "exclude"          # exclude | include_no_impute | impute
    donation_cap: bool = True

    def __post_init__(self) -> None:
        validate_rates(self.rates)
        validate_thresholds(self.thresholds)
        for name in (
            "q_gov",
            "ssm_standard",
            "lam",
            "base_donation",
            "consumption_rate",
            "institutional_m",
            "external_charity",
        ):
            value = getattr(self, name)
            if not _finite(value) or value < 0.0:
                raise ValueError(f"{name} must be finite and non-negative")
        if self.q_gov > 1.0 or self.consumption_rate > 1.0:
            raise ValueError("q_gov and consumption_rate must not exceed 1")
        if self.charity_path not in ("defer", "direct"):
            raise ValueError("charity_path must be 'defer' or 'direct'")
        if self.convention not in ("exclude", "include_no_impute", "impute"):
            raise ValueError("unknown in-kind convention")


@dataclass(frozen=True)
class YearResult:
    accounts: Accounts
    wealth: list[float]
    savings: list[float]
    income: list[float]
    consumption: list[float]
    taxes: list[float]
    donations: list[float]
    social: list[float]
    charity: list[float]
    in_kind: list[float]
    sum_income: float
    sum_consumption: float
    sum_tax: float
    sum_donations: float
    social_transfer: float
    institutional_m: float
    delta_total_wealth: float
    residual_true: float
    residual_doc: float
    h_plus_m: float
    fund_available: float


def run_year(
    households: Sequence[Household],
    policy: YearPolicy,
    accounts: Accounts,
) -> YearResult:
    """Run one year and return the accounting residuals.

    ``residual_doc`` uses the document's current identity with ``-m``.
    ``residual_true`` compares against the actual boundary outflow:
    consumption paid by households + external charity payments + institutional
    payment (the in-kind service is not an extra outflow when it is already in C).
    """
    hh = list(households)
    if not hh:
        raise ValueError("at least one household is required")
    for value in (accounts.U, accounts.G, accounts.K):
        if not _finite(value) or value < 0.0:
            raise ValueError("account balances must be finite and non-negative")

    n = len(hh)
    low = [i for i, h in enumerate(hh) if h.group == "low"]
    m = policy.institutional_m
    if m > 0.0 and not low:
        raise ValueError("institutional payment requires at least one low-income household")

    base_tax = [tax(h.income, policy.rates, policy.thresholds) for h in hh]

    donations = []
    for i, h in enumerate(hh):
        requested = policy.lam * policy.base_donation if h.group == "high" else 0.0
        if requested < 0.0:
            raise ValueError("requested donation must be non-negative")
        if policy.donation_cap:
            # Conservative cap: start-of-year savings plus pre-donation income.
            cap = max(0.0, h.savings) + max(0.0, h.income - base_tax[i])
            donations.append(min(requested, cap))
        else:
            donations.append(requested)

    taxable = [max(h.income - donations[i], 0.0) for i, h in enumerate(hh)]
    taxes = [tax(value, policy.rates, policy.thresholds) for value in taxable]
    revenue = sum(taxes)
    quota = policy.q_gov * revenue
    available = accounts.U + quota - m
    if available < -TOL_AGG:
        raise ValueError("special fund cannot cover the institutional payment")
    need = policy.ssm_standard * len(low)
    social_total = min(need, max(0.0, available))

    social = [0.0] * n
    if low and social_total > 0.0:
        per_low = social_total / len(low)
        for i in low:
            social[i] = per_low

    donations_total = sum(donations)
    charity_pool = accounts.K + donations_total
    charity = [0.0] * n
    external_charity = policy.external_charity
    if policy.charity_path == "direct" and low:
        per_low = charity_pool / len(low)
        for i in low:
            charity[i] = per_low
    if sum(charity) + external_charity > charity_pool + TOL_AGG:
        raise ValueError("charity payments exceed available funds")

    in_kind = [0.0] * n
    if m > 0.0:
        per_low = m / len(low)
        for i in low:
            in_kind[i] = per_low

    consumption = []
    resources = []
    for i, h in enumerate(hh):
        imputed = in_kind[i] if policy.convention == "impute" else 0.0
        resource = (
            h.income
            - taxes[i]
            + social[i]
            + charity[i]
            - donations[i]
            + imputed
        )
        spending = policy.consumption_rate * max(resource, 0.0)
        if policy.convention in ("include_no_impute", "impute"):
            spending += in_kind[i]
        resources.append(resource)
        consumption.append(spending)

    new_wealth = [h.wealth + resources[i] - consumption[i] for i, h in enumerate(hh)]
    new_savings = [
        max(0.0, h.savings + resources[i] - consumption[i]) for i, h in enumerate(hh)
    ]

    new_accounts = Accounts(
        U=accounts.U + quota - social_total - m,
        G=accounts.G + (1.0 - policy.q_gov) * revenue,
        K=accounts.K + donations_total - sum(charity) - external_charity,
    )

    delta = (
        sum(new_wealth) + new_accounts.U + new_accounts.G + new_accounts.K
    ) - (sum(h.wealth for h in hh) + accounts.U + accounts.G + accounts.K)
    external = sum(consumption) + external_charity
    if policy.convention == "exclude":
        external += m
    residual_true = delta - (sum(h.income for h in hh) - external)
    residual_doc = delta - (
        sum(h.income for h in hh) - sum(consumption) - external_charity - m
    )

    return YearResult(
        accounts=new_accounts,
        wealth=new_wealth,
        savings=new_savings,
        income=[h.income for h in hh],
        consumption=consumption,
        taxes=taxes,
        donations=donations,
        social=social,
        charity=charity,
        in_kind=in_kind,
        sum_income=sum(h.income for h in hh),
        sum_consumption=sum(consumption),
        sum_tax=revenue,
        sum_donations=donations_total,
        social_transfer=social_total,
        institutional_m=m,
        delta_total_wealth=delta,
        residual_true=residual_true,
        residual_doc=residual_doc,
        h_plus_m=social_total + m,
        fund_available=accounts.U + quota,
    )


# --------------------------------------------------------------------------
# P4: deterministic report
# --------------------------------------------------------------------------
def make_households(seed: int = SEED, count: int = 200) -> list[Household]:
    """Deterministic synthetic sample. Illustrative only, not project data."""
    rng = random.Random(seed)
    weights = (0.175, 0.275, 0.30, 0.175, 0.075)
    means = {
        "low": 20000.0,
        "lower_mid": 35000.0,
        "mid": 55000.0,
        "upper_mid": 90000.0,
        "high": 200000.0,
    }
    households: list[Household] = []
    for _ in range(count):
        group = rng.choices(GROUPS, weights=weights, k=1)[0]
        income = means[group] * rng.uniform(0.8, 1.2)
        savings = rng.uniform(0.0, 150000.0)
        fixed_assets = rng.uniform(0.0, 300000.0)
        debt = debt_for(group, fixed_assets)
        _, wealth = balance_sheet(savings, fixed_assets, debt)
        households.append(Household(group, income, savings, wealth))
    return households


def run_path(
    convention: str,
    charity_path: str,
    seed: int = SEED,
    years: int = 50,
) -> dict:
    """Run the deterministic 50-year fixture for one convention/path."""
    households = make_households(seed)
    accounts = Accounts()
    max_true = 0.0
    max_doc = 0.0
    for _ in range(years):
        policy = YearPolicy(
            convention=convention,
            charity_path=charity_path,
            lam=0.5,
            base_donation=2000.0,
            institutional_m=30.0,
        )
        result = run_year(households, policy, accounts)
        max_true = max(max_true, abs(result.residual_true))
        max_doc = max(max_doc, abs(result.residual_doc))
        accounts = result.accounts
        households = [
            Household(
                group=h.group,
                income=h.income * 1.05,
                savings=result.savings[i],
                wealth=result.wealth[i],
            )
            for i, h in enumerate(households)
        ]
    return {
        "convention": convention,
        "charity": charity_path,
        "years": years,
        "max_abs_residual_true": max_true,
        "max_abs_residual_doc": max_doc,
        "final_U": accounts.U,
        "final_G": accounts.G,
        "final_K": accounts.K,
        "valid": convention in ("exclude", "impute"),
    }


def build_report(seed: int = SEED) -> dict:
    scenarios = [
        run_path(convention, charity, seed)
        for convention in ("exclude", "include_no_impute", "impute")
        for charity in ("defer", "direct")
    ]
    valid = [s for s in scenarios if s["valid"]]
    exclude = [s for s in scenarios if s["convention"] == "exclude"]
    return {
        "seed": seed,
        "tolerance": TOL_AGG,
        "python": platform.python_version(),
        "scenarios": scenarios,
        "max_abs_residual_true_valid": max(
            (s["max_abs_residual_true"] for s in valid), default=0.0
        ),
        "max_abs_residual_doc_exclude": max(
            (s["max_abs_residual_doc"] for s in exclude), default=0.0
        ),
        "defect_scenarios": [s for s in scenarios if not s["valid"]],
    }


if __name__ == "__main__":
    print(json.dumps(build_report(), ensure_ascii=False, indent=2, sort_keys=True))
