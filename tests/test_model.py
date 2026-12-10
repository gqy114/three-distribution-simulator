"""Tests for the reference kernel: P1 (D-1, D-2, D-5, D-10),
P2 (D-3, D-4, D-6, D-8) and P4 (determinism)."""

import json
import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from reference import model as m  # noqa: E402


class TaxTests(unittest.TestCase):
    """D-1 and D-2."""

    def test_values(self):
        expected = {
            0.0: 0.0,
            5.0: 0.25,
            10.0: 0.5,
            20.0: 1.5,
            30.0: 3.5,
            40.0: 6.5,
            45.0: 8.25,
            50.0: 10.0,
            100.0: 27.5,
        }
        for x, value in expected.items():
            self.assertAlmostEqual(m.tax(x), value, places=12, msg=f"x={x}")

    def test_threshold_continuity_and_slopes(self):
        for k, b in enumerate(m.DOC_TEST_THRESHOLDS):
            left = m.tax(b - 1e-9)
            right = m.tax(b)
            self.assertLess(abs(right - left), 1e-8)
            left_slope = (m.tax(b) - m.tax(b - 1e-6)) / 1e-6
            right_slope = (m.tax(b + 1e-6) - m.tax(b)) / 1e-6
            self.assertAlmostEqual(left_slope, m.DEFAULT_RATES[k], places=5)
            self.assertAlmostEqual(right_slope, m.DEFAULT_RATES[k + 1], places=5)

    def test_monotone_and_convex(self):
        values = [m.tax(i * 0.5) for i in range(201)]
        for a, b in zip(values, values[1:]):
            self.assertGreaterEqual(b, a - 1e-12)
        for i in range(len(values) - 2):
            second = values[i + 2] - 2 * values[i + 1] + values[i]
            self.assertGreaterEqual(second, -1e-12)

    def test_cross_bracket_deduction(self):
        self.assertAlmostEqual(m.tax(45.0), 8.25, places=12)
        self.assertAlmostEqual(m.tax(5.0), 0.25, places=12)
        self.assertAlmostEqual(m.tax_saving(45.0, 40.0), 8.0, places=12)
        self.assertAlmostEqual(m.tax_saving(10.0, 30.0), 0.5, places=12)

    def test_top_slice_integral(self):
        def direct(X, donation):
            low = max(X - donation, 0.0)
            total = 0.0
            for j in range(5):
                upper = X if j == 4 else min(X, m.DOC_TEST_THRESHOLDS[j])
                lower = max(low, 0.0 if j == 0 else m.DOC_TEST_THRESHOLDS[j - 1])
                if upper > lower:
                    total += m.DEFAULT_RATES[j] * (upper - lower)
            return total

        rng = random.Random(11)
        for _ in range(5000):
            X = rng.uniform(0.0, 200.0)
            donation = rng.uniform(0.0, 200.0)
            self.assertAlmostEqual(
                m.tax_saving(X, donation), direct(X, donation), places=12
            )

    def test_double_count_of_saving(self):
        X, donation = 45.0, 40.0
        paid = m.tax(X - donation)
        saving = m.tax_saving(X, donation)
        correct = X - paid - donation
        wrong = correct + saving
        self.assertAlmostEqual(correct, 4.75, places=12)
        self.assertAlmostEqual(wrong - correct, 8.0, places=12)


class DebtTests(unittest.TestCase):
    """D-5: eight per-household fixtures."""

    def test_group_fixtures(self):
        self.assertEqual(m.debt_for("low", 100.0), 0.0)
        self.assertAlmostEqual(m.debt_for("lower_mid", 100.0), 30.0)
        self.assertAlmostEqual(m.debt_for("mid", 100.0), 30.0)
        self.assertAlmostEqual(m.debt_for("upper_mid", 100.0), 30.0)
        self.assertEqual(m.debt_for("high", 100.0), 0.0)

    def test_zero_fixed_assets(self):
        for group in m.GROUPS:
            self.assertEqual(m.debt_for(group, 0.0), 0.0)

    def test_balance_sheet(self):
        assets, wealth = m.balance_sheet(0.0, 100.0, 30.0)
        self.assertAlmostEqual(assets, 100.0)
        self.assertAlmostEqual(wealth, 70.0)
        self.assertAlmostEqual(wealth + 30.0, assets)
        with self.assertRaises(ValueError):
            m.balance_sheet(-1.0, 100.0, 0.0)

    def test_perturbation_band(self):
        self.assertAlmostEqual(m.debt_for("mid", 100.0, epsilon=0.04, delta=0.04), 34.0)
        self.assertAlmostEqual(m.debt_for("mid", 100.0, epsilon=-0.04, delta=0.04), 26.0)
        with self.assertRaises(ValueError):
            m.debt_for("mid", 100.0, epsilon=0.05, delta=0.04)
        with self.assertRaises(ValueError):
            m.debt_for("mid", 100.0, epsilon=-0.05, delta=0.04)
        with self.assertRaises(ValueError):
            m.debt_for("mid", 100.0, epsilon=0.05)
        with self.assertRaises(ValueError):
            m.debt_for("low", 100.0, epsilon=0.01, delta=0.04)

    def test_symmetric_out_of_band_still_fails(self):
        # Average ratio is exactly 30 %, but each household is out of band.
        with self.assertRaises(ValueError):
            m.debt_for("mid", 100.0, epsilon=0.05, delta=0.04)
        with self.assertRaises(ValueError):
            m.debt_for("mid", 100.0, epsilon=-0.05, delta=0.04)


class SliderTests(unittest.TestCase):
    """D-10."""

    def test_identity(self):
        self.assertEqual(
            m.adjust_rates(m.DEFAULT_RATES, (0.0, 0.0, 0.0, 0.0, 0.0)),
            m.DEFAULT_RATES,
        )

    def test_five_points(self):
        self.assertEqual(
            m.adjust_rates(m.DEFAULT_RATES, (0.05, 0.05, 0.05, 0.05, 0.05)),
            (0.10, 0.15, 0.25, 0.35, 0.40),
        )

    def test_lower_bound_to_zero(self):
        self.assertEqual(
            m.adjust_rates(m.DEFAULT_RATES, (-0.05, 0.0, 0.0, 0.0, 0.0)),
            (0.0, 0.10, 0.20, 0.30, 0.35),
        )

    def test_reject_band(self):
        with self.assertRaises(ValueError):
            m.adjust_rates(m.DEFAULT_RATES, (0.06, 0.0, 0.0, 0.0, 0.0))

    def test_reject_fractional_step(self):
        with self.assertRaises(ValueError):
            m.adjust_rates(m.DEFAULT_RATES, (0.0, 0.005, 0.0, 0.0, 0.0))

    def test_reject_non_increasing(self):
        with self.assertRaises(ValueError):
            m.adjust_rates(m.DEFAULT_RATES, (0.05, 0.0, 0.0, 0.0, 0.0))


class AccountingTests(unittest.TestCase):
    """D-3, D-4, D-6, D-8."""

    def setUp(self):
        self.households = [
            m.Household("low", 50000.0, 10000.0, 20000.0),
            m.Household("low", 40000.0, 5000.0, 15000.0),
            m.Household("high", 300000.0, 100000.0, 500000.0),
            m.Household("mid", 80000.0, 20000.0, 60000.0),
        ]
        self.accounts = m.Accounts(1000.0, 500.0, 0.0)
        self.kwargs = dict(
            q_gov=0.10,
            ssm_standard=1500.0,
            lam=0.5,
            base_donation=2000.0,
            consumption_rate=0.7,
            institutional_m=30.0,
        )

    def run_year(self, convention="exclude", charity="defer", households=None):
        policy = m.YearPolicy(
            convention=convention, charity_path=charity, **self.kwargs
        )
        return m.run_year(households or self.households, policy, self.accounts)

    def test_identity_exclude(self):
        result = self.run_year("exclude")
        self.assertAlmostEqual(result.residual_doc, 0.0, delta=1e-9)
        self.assertAlmostEqual(result.residual_true, 0.0, delta=1e-9)

    def test_identity_impute(self):
        result = self.run_year("impute")
        self.assertAlmostEqual(result.residual_true, 0.0, delta=1e-9)
        self.assertAlmostEqual(result.residual_doc, 30.0, delta=1e-9)

    def test_identity_include_without_imputation(self):
        result = self.run_year("include_no_impute")
        self.assertAlmostEqual(result.residual_doc, 0.0, delta=1e-9)
        self.assertAlmostEqual(result.residual_true, -30.0, delta=1e-9)

    def test_charity_direct_path(self):
        result = self.run_year("exclude", "direct")
        self.assertAlmostEqual(result.accounts.K, 0.0, delta=1e-9)
        self.assertAlmostEqual(sum(result.charity), result.sum_donations, delta=1e-9)
        self.assertAlmostEqual(result.residual_true, 0.0, delta=1e-9)

    def test_charity_external_payment(self):
        policy = m.YearPolicy(
            convention="exclude",
            charity_path="defer",
            external_charity=500.0,
            **self.kwargs,
        )
        result = m.run_year(self.households, policy, self.accounts)
        self.assertAlmostEqual(result.accounts.K, 500.0, delta=1e-9)
        self.assertAlmostEqual(result.residual_true, 0.0, delta=1e-9)
        self.assertAlmostEqual(result.residual_doc, 0.0, delta=1e-9)

    def test_charity_external_payment_cannot_exceed_pool(self):
        policy = m.YearPolicy(
            convention="exclude",
            charity_path="defer",
            external_charity=2000.0,
            **self.kwargs,
        )
        with self.assertRaises(ValueError):
            m.run_year(self.households, policy, self.accounts)

    def test_account_constraints(self):
        for convention in ("exclude", "include_no_impute", "impute"):
            result = self.run_year(convention)
            self.assertGreaterEqual(result.accounts.U, -1e-9)
            self.assertGreaterEqual(result.accounts.G, -1e-9)
            self.assertGreaterEqual(result.accounts.K, -1e-9)
            self.assertLessEqual(result.h_plus_m, result.fund_available + 1e-6)
            self.assertLessEqual(
                sum(result.charity), self.accounts.K + result.sum_donations + 1e-6
            )
            self.assertGreaterEqual(min(result.wealth), -1e-9)

    def test_donation_cap(self):
        hh = [m.Household("high", 50000.0, 5000.0, 4000.0)]
        policy = m.YearPolicy(
            lam=1.0, base_donation=1_000_000.0, institutional_m=0.0
        )
        result = m.run_year(hh, policy, m.Accounts())
        self.assertLess(result.sum_donations, 1_000_000.0)
        self.assertLessEqual(result.sum_donations, 51500.0 + 1e-6)
        self.assertGreaterEqual(result.wealth[0], -1e-9)

    def test_without_cap_goes_negative(self):
        hh = [m.Household("high", 50000.0, 5000.0, 4000.0)]
        policy = m.YearPolicy(
            lam=1.0,
            base_donation=1_000_000.0,
            institutional_m=0.0,
            donation_cap=False,
        )
        result = m.run_year(hh, policy, m.Accounts())
        self.assertLess(result.wealth[0], 0.0)

    def test_social_security_boundary_years(self):
        low = [m.Household("low", 20000.0, 0.0, 0.0) for _ in range(10)]
        one_high = [m.Household("high", 200000.0, 0.0, 0.0)]
        ten_high = [m.Household("high", 200000.0, 0.0, 0.0) for _ in range(10)]
        policy = m.YearPolicy(institutional_m=0.0)

        tight = m.run_year(low + one_high, policy, m.Accounts())
        # 10 low households pay 5 % on 20,000 each; the high household pays 42,500.
        self.assertAlmostEqual(tight.sum_tax, 52500.0, delta=1e-6)
        self.assertAlmostEqual(tight.social_transfer, 5250.0, delta=1e-6)
        self.assertLessEqual(max(tight.social), 1500.0 + 1e-9)

        ample = m.run_year(low + ten_high, policy, m.Accounts())
        self.assertAlmostEqual(ample.social_transfer, 15000.0, delta=1e-6)
        self.assertAlmostEqual(max(ample.social), 1500.0, delta=1e-9)
        self.assertGreater(ample.accounts.U, 0.0)


class ReportTests(unittest.TestCase):
    """P4: deterministic, reproducible report."""

    def test_determinism(self):
        first = json.dumps(m.build_report(), sort_keys=True, ensure_ascii=False)
        second = json.dumps(m.build_report(), sort_keys=True, ensure_ascii=False)
        self.assertEqual(first, second)

    def test_valid_residuals(self):
        report = m.build_report()
        self.assertLess(report["max_abs_residual_true_valid"], m.TOL_AGG)
        self.assertLess(report["max_abs_residual_doc_exclude"], m.TOL_AGG)
        self.assertTrue(report["defect_scenarios"])
        for scenario in report["defect_scenarios"]:
            self.assertEqual(scenario["convention"], "include_no_impute")
            self.assertAlmostEqual(
                abs(scenario["max_abs_residual_true"]), 30.0, delta=1e-6
            )

    def test_metadata(self):
        report = m.build_report()
        self.assertEqual(report["seed"], m.SEED)
        self.assertEqual(report["tolerance"], m.TOL_AGG)
        self.assertEqual(len(report["scenarios"]), 6)


if __name__ == "__main__":
    unittest.main()
