"""Phase 4.1 independent audit: opening-state integrity, diagnostics, exports,
API permissions, transmission fields, summary/full parity and cache behaviour.

Runs against a Phase 4.1 backend checkout (PR #9 fe1751b or later). On the old
main branch the module is skipped explicitly because the backend/API features
and FastAPI dependencies do not exist; scripts/phase4_audit_phase41.py fails a
Phase 4.1 run if this module is skipped. Expected failures mark newly discovered
open defects, never waived assertions.
"""

import copy
import csv
import dataclasses
import json
import math
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

try:
    from fastapi.testclient import TestClient
    from backend.api import app, cache, slot
    from backend.errors import Invalid
    from backend.experiment_store import (
        DonationPolicy,
        capture_experiment,
        load_experiment,
    )
    from backend.experiments import ExperimentSpec
    from backend.exporters import export_experiment_bundle
    from backend.grouping import build_group_history
    from backend.interaction_analysis import (
        build_interaction_scenarios,
        interaction_from_paths,
        interaction_paths,
    )
    from backend.parameters import capabilities
    from backend.policy_analysis import analyze_policy
    from backend.requests import Batch, Comparison, Interaction, Run, Changes
    from backend.serialization import serialize_comparison
    from backend.service import VERSION
    from backend.simulation import (
        Accounts,
        AnnualResult,
        HouseholdAgent,
        Scenario,
        compare,
        simulate,
    )
    from backend.statistics import Metric
    HAS_PHASE41 = hasattr(__import__("backend.simulation", fromlist=["AnnualResult"]).AnnualResult,
                          "opening_sample")
except Exception as exc:  # old main: backend.api/FastAPI/pydantic absent
    HAS_PHASE41 = False
    _IMPORT_ERROR = exc

GROUPS = ("low", "lower_mid", "mid", "upper_mid", "high")
RATES = (0.05, 0.10, 0.20, 0.30, 0.35)
THRESHOLDS = (30000.0, 60000.0, 100000.0, 200000.0)
EXAMPLE = None

try:
    HAS_412 = HAS_PHASE41 and "donor_bases" in {
        field.name for field in dataclasses.fields(AnnualResult)
    }
except Exception:
    HAS_412 = False


def resolved_in_412(func):
    """P41-01/02/03 are ordinary regressions on 11db25a+; on legacy fe1751b
    the original counterexamples remain expected failures so old evidence can
    still be reproduced."""
    return func if HAS_412 else unittest.expectedFailure(func)


def load_example():
    global EXAMPLE
    if EXAMPLE is None:
        path = Path(__file__).resolve().parents[1] / "examples/phase4-test.json"
        if not path.exists():
            # When run with PYTHONPATH=target, the example belongs to the target repo.
            import backend
            path = Path(backend.__file__).resolve().parents[1] / "examples/phase4-test.json"
        EXAMPLE = json.loads(path.read_text(encoding="utf-8"))
    return copy.deepcopy(EXAMPLE)


def weighted_gini(values, weights):
    total = math.fsum(w * v for w, v in zip(weights, values))
    if total <= 0:
        return None
    wsum = math.fsum(weights)
    pair = math.fsum(
        wi * wj * abs(vi - vj)
        for i, (vi, wi) in enumerate(zip(values, weights))
        for j, (vj, wj) in enumerate(zip(values, weights))
        if j > i
    )
    return pair / (wsum * total)


def close(a, b, tol=1e-9):
    return a is not None and b is not None and abs(a - b) <= tol * max(1.0, abs(a), abs(b))


def strip_cache(value):
    if isinstance(value, dict):
        return {k: strip_cache(v) for k, v in value.items() if k != "cache"}
    if isinstance(value, list):
        return [strip_cache(v) for v in value]
    return value


@unittest.skipUnless(HAS_PHASE41, "Phase 4.1 backend/API dependencies not present (old main)")
class Phase41AuditTests(unittest.TestCase):
    def setUp(self):
        self.data = load_example()
        self.data.update(years=3, intervention_year=1, policy={"intensity": 2.0})
        self.data["baseline"]["debt_half_width"] = 0.2
        self.req = Comparison.model_validate(self.data)
        self.h, self.a, self.b = self.req.inputs()
        self.g = self.req.grouping.domain()
        cache.paths.clear()
        cache.responses.clear()
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.addCleanup(cache.paths.clear)
        self.addCleanup(cache.responses.clear)

    def payload(self, **overrides):
        data = copy.deepcopy(self.data)
        for key, value in overrides.items():
            if value is _DELETE:
                data.pop(key, None)
            else:
                data[key] = value
        return data

    def base_payload(self, **overrides):
        data = self.payload(**overrides)
        for key in ("policy", "intervention_year"):
            if key not in overrides:
                data.pop(key, None)
        return data

    def post(self, path, payload, expected=200):
        response = self.client.post("/api/" + path, json=payload)
        self.assertEqual(response.status_code, expected, response.text[:400])
        return response.json() if response.status_code < 300 else response

    def error(self, path, payload, expected=422):
        response = self.post(path, payload, expected)
        body = response.json()
        self.assertIn("error", body)
        err = body["error"]
        self.assertIn("code", err)
        self.assertIn("field", err)
        self.assertIn("message", err)
        self.assertIn("details", err)
        self.assertRegex(err["message"], r"[\u4e00-\u9fff]")
        text = response.text
        for forbidden in ("Traceback", "C:\\", "C:/Users", "/home/", "SECRET"):
            self.assertNotIn(forbidden, text)
        return err

    def run_post(self, payload, expected=200):
        response = self.client.post("/api/compare", json=payload)
        self.assertEqual(response.status_code, expected, response.text[:400])
        return response.json()

    # ------------------------------------------------------------------
    # 5.1 interaction opening / metadata validation
    # ------------------------------------------------------------------
    def interaction_fixture(self):
        self.data["years"] = 3
        self.data["intervention_year"] = 1
        req = Comparison.model_validate(self.data)
        h, a, b = req.inputs()
        changes = {
            "secondary_changes": {"medical_standard": 3000.0},
            "third_changes": {"intensity": 0.0},
        }
        paths = interaction_paths(h, a, b, intervention_year=1, **changes)
        policies = build_interaction_scenarios(b, **changes)
        return h, a, b, policies, paths

    def test_interaction_opening_validation_and_math(self):
        h, a, b, policies, paths = self.interaction_fixture()
        report = interaction_from_paths(paths, baseline=b, policies=policies, intervention_year=1)
        self.assertEqual([y.year for y in report.years], [1, 2, 3])

        def find(year, key):
            return next(t for t in report.years[year - 1].terms if t.key == key)

        # independent weighted sums for tax and net wealth share
        for key in ("total:government_tax", "total:donation", "total:net_wealth"):
            z = {}
            for name in ("S0", "S2", "S3", "S23"):
                result = paths[name][1]
                if key == "total:government_tax":
                    z[name] = math.fsum(r.household.weight * r.tax for r in result.households)
                elif key == "total:donation":
                    z[name] = math.fsum(r.household.weight * r.donation for r in result.households)
                else:
                    z[name] = math.fsum(r.household.weight * r.wealth for r in result.households)
            term = find(2, key)
            expected = z["S23"] - z["S2"] - z["S3"] + z["S0"]
            self.assertTrue(close(term.interaction.value, expected), (key, term.interaction.value, expected))
            unit = "CNY/year" if key != "total:net_wealth" else "CNY"
            self.assertEqual(term.interaction.unit, unit)
            self.assertEqual(term.difference_unit, unit)

        # share: independent group low net wealth share; interaction is percentage points
        z = {}
        for name in ("S0", "S2", "S3", "S23"):
            result = paths[name][1]
            total = math.fsum(r.household.weight * r.wealth for r in result.households)
            low = math.fsum(r.household.weight * r.wealth for r in result.households
                            if r.household.group == "low")
            z[name] = low / total
        term = find(2, "low:net_wealth_share")
        expected_pp = (z["S23"] - z["S2"] - z["S3"] + z["S0"]) * 100.0
        self.assertTrue(close(term.interaction.value, expected_pp), (term.interaction.value, expected_pp))
        self.assertEqual(term.interaction.unit, "percentage_point")
        self.assertEqual(term.value_unit, "ratio")

        # Gini: independent weighted pairwise formula, ratio difference (not percentage points)
        z = {}
        for name in ("S0", "S2", "S3", "S23"):
            result = paths[name][1]
            z[name] = weighted_gini(
                [r.wealth for r in result.households],
                [r.household.weight for r in result.households],
            )
        term = find(2, "total:wealth_gini")
        expected = z["S23"] - z["S2"] - z["S3"] + z["S0"]
        self.assertTrue(close(term.interaction.value, expected), (term.interaction.value, expected))
        self.assertEqual(term.interaction.unit, "ratio")

        # opening accounts and household conditions are independently validated
        for account in ("government", "medical", "charity"):
            changed = simulate(h, replace(a, **{account: getattr(a, account) + 1}), policies["S2"])
            with self.subTest(account=account), self.assertRaisesRegex(ValueError, "期初账户"):
                interaction_from_paths(dict(paths, S2=changed), baseline=b, policies=policies,
                                       intervention_year=1)

        def swapped(index, **kwargs):
            rows = list(h)
            rows[index] = replace(rows[index], **kwargs)
            return tuple(rows)

        cases = {
            "savings_total_same": (swapped(0, savings=h[0].savings + 1), None),
            "savings_swap": None,
            "fixed_assets": (swapped(0, fixed_assets=h[0].fixed_assets + 1), None),
            "epsilon": (swapped(1, epsilon=0.01), None),
            "people": (swapped(0, people=h[0].people + 1), None),
            "weight": (swapped(0, weight=h[0].weight + 0.5), None),
            "group": (swapped(0, group="high"), None),
        }
        # savings swap keeps total savings constant
        swap = list(h)
        swap[0], swap[1] = replace(swap[0], savings=h[1].savings), replace(swap[1], savings=h[0].savings)
        cases["savings_swap"] = (tuple(swap), None)
        for label, (rows, _) in cases.items():
            changed = simulate(rows, a, policies["S2"])
            with self.subTest(label=label), self.assertRaisesRegex(ValueError, "初始家庭|初始家庭编号"):
                interaction_from_paths(dict(paths, S2=changed), baseline=b, policies=policies,
                                       intervention_year=1)

        # household order should not change the economic result
        reordered = {name: tuple(replace(r, households=tuple(reversed(r.households)))
                                 for r in path) for name, path in paths.items()}
        report2 = interaction_from_paths(reordered, baseline=b, policies=policies, intervention_year=1)
        self.assertEqual(find(2, "total:government_tax").interaction.value,
                         next(t for t in report2.years[1].terms
                              if t.key == "total:government_tax").interaction.value)

        # horizon, missing metadata, policy labels and S23 combination
        with self.assertRaisesRegex(ValueError, "期限"):
            interaction_from_paths(dict(paths, S2=paths["S2"][:-1]), baseline=b,
                                   policies=policies, intervention_year=1)
        with self.assertRaisesRegex(ValueError, "缺少可核对"):
            changed = {name: (replace(path[0], opening_sample=()),) + path[1:]
                       for name, path in paths.items()}
            interaction_from_paths(changed, baseline=b, policies=policies, intervention_year=1)
        with self.assertRaisesRegex(ValueError, "期初账户"):
            changed = {name: (replace(path[0], opening_accounts=None),) + path[1:]
                       for name, path in paths.items()}
            interaction_from_paths(changed, baseline=b, policies=policies, intervention_year=1)
        with self.assertRaisesRegex(ValueError, "实际使用|联合方案|基准规则"):
            interaction_from_paths(dict(paths, S2=paths["S3"]), baseline=b,
                                   policies=policies, intervention_year=1)
        with self.assertRaisesRegex(ValueError, "联合方案|基准规则"):
            interaction_from_paths(paths, baseline=b,
                                   policies=dict(policies, S23=b), intervention_year=1)

    @resolved_in_412
    def test_p41_01_interaction_metadata_tamper_bypass(self):
        """P41-01 regression: same opening/applied metadata may not accompany tampered results."""
        h, a, b, policies, paths = self.interaction_fixture()
        # Snapshot 1 is pre-policy (intervention_year=1); tamper an affected snapshot (year 2)
        s2 = paths["S2"][1]
        tampered_rows = tuple(
            replace(
                r, tax=r.tax + 5, wealth=r.wealth + 100,
                household=replace(r.household, savings=r.household.savings + 100),
            )
            for r in s2.households
        )
        tampered = replace(
            s2, households=tampered_rows,
            accounts=Accounts(s2.accounts.medical + 1, s2.accounts.government,
                              s2.accounts.charity),
        )
        with self.assertRaises(ValueError):
            interaction_from_paths(dict(paths, S2=(paths["S2"][0], tampered, paths["S2"][2])),
                                   baseline=b, policies=policies, intervention_year=1)
        # donor base and ledger error are part of the replay comparison as well
        self.assertTrue(s2.donor_bases)
        tampered_bases = replace(s2, donor_bases=tuple(
            (hid, amount + 1.0) for hid, amount in s2.donor_bases))
        with self.assertRaises(ValueError):
            interaction_from_paths(
                dict(paths, S2=(paths["S2"][0], tampered_bases, paths["S2"][2])),
                baseline=b, policies=policies, intervention_year=1)
        tampered_error = replace(s2, balance_error=s2.balance_error + 0.01)
        with self.assertRaises(ValueError):
            interaction_from_paths(
                dict(paths, S2=(paths["S2"][0], tampered_error, paths["S2"][2])),
                baseline=b, policies=policies, intervention_year=1)
        # row reordering remains accepted by stable household id
        reordered = {name: tuple(replace(r, households=tuple(reversed(r.households)))
                                 for r in path) for name, path in paths.items()}
        self.assertEqual(interaction_from_paths(
            reordered, baseline=b, policies=policies, intervention_year=1).years[1].year, 2)

    @resolved_in_412
    def test_p41_02_interaction_missing_applied_rules_accepted(self):
        """P41-02 regression: applied_rules is mandatory and missing metadata is rejected."""
        h, a, b, policies, paths = self.interaction_fixture()
        missing = {
            name: tuple(replace(r, applied_rules=None) for r in path)
            for name, path in paths.items()
        }
        with self.assertRaises(ValueError):
            interaction_from_paths(missing, baseline=b, policies=policies, intervention_year=1)

    @resolved_in_412
    def test_p41_02b_interaction_tampered_donation_accepted(self):
        """P41-02 regression: changing donation in an affected S3 year is rejected."""
        h, a, b, policies, paths = self.interaction_fixture()
        s3 = paths["S3"][1]
        tampered = replace(s3, households=tuple(
            replace(r, donation=r.donation + 7) for r in s3.households))
        with self.assertRaises(ValueError):
            interaction_from_paths(dict(paths, S3=(paths["S3"][0], tampered, paths["S3"][2])),
                                   baseline=b, policies=policies, intervention_year=1)

    # ------------------------------------------------------------------
    # 5.2 policy-change diagnostics
    # ------------------------------------------------------------------
    def diagnose(self, baseline, policy, *, years=4, intervention_year=1, grouping=None):
        base_req = Comparison.model_validate(dict(self.data, years=years,
                                                  intervention_year=intervention_year))
        h, a, _ = base_req.inputs()
        b = replace(baseline, years=years)
        p = replace(policy, years=years)
        x, y = compare(h, a, b, p, intervention_year=intervention_year)
        g = grouping or base_req.grouping.domain()
        report = analyze_policy(h, a, x, y, b, p, intervention_year=intervention_year,
                                grouping=g)
        return report.diagnostics

    def param_changes(self, diagnostics):
        return [(d.year, d.evidence.get("parameters")) for d in diagnostics
                if d.code == "parameter_changed"]

    def test_policy_change_diagnostics_matrix(self):
        b = self.b
        base_h = self.h
        # equal annual array and equal callable representations do not report a change
        equal_schedule = {y: b.rules.thresholds for y in range(1, 5)}
        self.assertFalse(self.param_changes(self.diagnose(
            b, replace(b, tax_threshold_schedule=equal_schedule), years=4)))
        self.assertFalse(self.param_changes(self.diagnose(
            b, replace(b, donation_amount=lambda h, t: 500.0), years=4,
            intervention_year=1)))
        self.assertFalse(self.param_changes(self.diagnose(
            b, replace(b, tax_threshold_schedule=None), years=4)))
        # same values via a different callable object
        self.assertFalse(self.param_changes(self.diagnose(
            b, replace(b, donation_amount=lambda h, t: b.donation_amount(h, t)), years=4)))

        # one parameter per field (all policy-adjustable fields plus direct Scenario fields)
        changed = {
            "rates": replace(b, rates=(0.05, 0.10, 0.20, 0.30, 0.40)),
            "thresholds": replace(b, rules=replace(b.rules, thresholds=(
                30000.0, 60000.0, 100000.0, 250000.0))),
            "intensity": replace(b, intensity=2.0),
            "medical_standard": replace(b, rules=replace(b.rules, medical_standard=3000.0)),
            "medical_surplus": replace(b, rules=replace(b.rules, medical_surplus="redistribute_low")),
            "charity": replace(b, rules=replace(b.rules, charity="reserve")),
            "spending_fraction": replace(b, rules=replace(b.rules, spending_fraction=0.5)),
            "wealth_basis": replace(b, rules=replace(b.rules, wealth_basis="assets")),
            "tax_threshold_schedule": replace(b, tax_threshold_schedule={
                1: b.rules.thresholds, 2: b.rules.thresholds,
                3: b.rules.thresholds, 4: (30000.0, 60000.0, 100000.0, 250000.0)}),
            "donation_amount": replace(b, donation_amount=lambda h, t: 900.0 if t == 1 else 500.0),
        }
        for field, policy in changed.items():
            diagnostics = self.diagnose(b, policy, years=4)
            rows = [(year, params) for year, params in self.param_changes(diagnostics)
                    if field in (params or ())]
            self.assertTrue(rows, f"no parameter_changed for {field}: {self.param_changes(diagnostics)}")
            if field == "tax_threshold_schedule":
                self.assertEqual([y for y, _ in rows], [4])
            if field == "donation_amount":
                self.assertIn(2, [y for y, _ in rows])

        # only one year changed in a dynamic schedule (years=4, intervention=1)
        only3 = replace(b, tax_threshold_schedule={
            y: (b.rules.thresholds if y != 3 else (30000.0, 60000.0, 100000.0, 250000.0))
            for y in range(1, 5)})
        rows = [y for y, params in self.param_changes(self.diagnose(b, only3, years=4))
                if "tax_threshold_schedule" in (params or ())]
        self.assertEqual(rows, [3])

        # only one household's donation changes at t=1 -> snapshot year 2
        def only_high(h, t):
            return 1000.0 if t == 1 and h.id == "4" else 500.0
        policy = replace(b, donation_amount=only_high)
        rows = [y for y, params in self.param_changes(self.diagnose(b, policy, years=4))
                if "donation_amount" in (params or ())]
        self.assertEqual(rows, [2])

        # never report policy changes before or at the intervention snapshot
        diagnostics = self.diagnose(b, changed["intensity"], years=4, intervention_year=2)
        self.assertFalse([d for d in diagnostics
                          if d.code == "parameter_changed" and d.year <= 2])

        # callback equality and side-effect observation: diagnostics should not add hidden
        # state to the economic result; record invocation count for the report
        calls = {"baseline": 0, "policy": 0}
        def base_cb(h, t):
            calls["baseline"] += 1
            return 500.0
        def policy_cb(h, t):
            calls["policy"] += 1
            return 500.0 if t != 1 else 600.0
        b2 = replace(b, donation_amount=base_cb)
        p2 = replace(b2, donation_amount=policy_cb)
        rows = self.param_changes(self.diagnose(b2, p2, years=3))
        self.assertTrue(rows)
        if HAS_412:
            # baseline path calls the callback for each of 3 years; the policy path
            # reuses the baseline prefix for year 1 and calls it for years 2–3. Diagnostics
            # must add zero calls by reading the recorded donor_bases.
            self.assertEqual(calls, {"baseline": 3, "policy": 2})
        else:
            # legacy fe1751b: diagnostics re-invoked callbacks (fixed in 11db25a)
            self.assertGreater(calls["baseline"], 3)
            self.assertGreater(calls["policy"], 3)

    # ------------------------------------------------------------------
    # 5.3 / 5.4 export, API and replay consistency
    # ------------------------------------------------------------------
    def test_export_api_python_replay(self):
        b_rep = replace(self.b, donation_amount=DonationPolicy("constant_amount", {"amount": 500.0}))
        # replace scenario years to match request? capture accepts baseline; use same 3 years
        rec = capture_experiment(
            experiment_id="audit", name="审计", baseline=b_rep, households=self.h,
            accounts=self.a, intervention_year=1, grouping=self.g, seed=42,
            model_version="phase4.1.1",
        )
        policy = replace(b_rep, intensity=2.0)
        with tempfile.TemporaryDirectory() as directory:
            paths = export_experiment_bundle(
                directory, record=rec, households=self.h, accounts=self.a,
                policy=policy, intervention_year=1,
                specs=[ExperimentSpec("gift", "捐赠", {"intensity": 2.0})],
                secondary_changes={}, third_changes={"intensity": 2.0},
            )
            self.assertEqual(paths["policy_effects.csv"].name, "policy_effects.csv")
            aggregate = json.loads(paths["aggregate_results.json"].read_bytes())
            with paths["policy_effects.csv"].open(encoding="utf-8-sig", newline="") as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual(len(aggregate["policyEffects"]["byYear"]), 3)
            self.assertEqual(aggregate["policyEffects"]["version"], "1.1")
            # initial sample metadata and reproduction scope
            self.assertEqual(aggregate["initialSample"]["weightedPopulation"], 11)
            self.assertEqual(aggregate["initialSample"]["weightedHouseholds"], 5)
            config = json.loads(paths["experiment_config.json"].read_bytes())
            self.assertNotIn("policyConfiguration", config)
            self.assertIn("policyConfiguration", aggregate)
            saved = load_experiment(paths["experiment_config.json"])
            self.assertEqual(saved.rerun(self.h, self.a), simulate(self.h, self.a, b_rep))

            # Python internal vs aggregate/CSV vs HTTP API
            py_payload = json.loads(serialize_comparison(
                self.h, self.a, self.b, replace(self.b, intensity=2.0),
                intervention_year=1, grouping=self.g))
            api = self.run_post(self.payload(output_level="full"))
            # the example baseline uses the same constant 500 donation as b_rep
            for scenario in ("baseline", "intervention"):
                self.assertEqual(
                    [f["totalNetWealthWan"] for f in api[scenario]],
                    [f["totalNetWealthWan"] for f in py_payload[scenario]],
                )

            for row in rows:
                m = aggregate["policyEffects"]["byYear"][int(row["year"]) - 1]["metrics"][row["metric"]]
                # CSV uses full float repr; compare all common fields
                for key in ("baseline", "intervention", "effect", "absoluteChange",
                            "relativeChange", "percentagePointChange"):
                    cell = row[key]
                    expected = None if cell == "" else float(cell)
                    self.assertEqual(expected, m[key], (row["metric"], key))
                self.assertEqual(row["effectUnit"], m["effectUnit"])
                self.assertEqual(m["value"], m["intervention"])
                self.assertEqual(m["available"], m["interventionAvailable"])
                if m["baselineAvailable"] and m["interventionAvailable"]:
                    self.assertEqual(m["absoluteChange"], m["intervention"] - m["baseline"])
                    if m["baseline"] > 0:
                        self.assertEqual(m["relativeChange"],
                                         (m["intervention"] - m["baseline"]) / m["baseline"])
                    else:
                        self.assertIsNone(m["relativeChange"])
                        self.assertTrue(m["relativeReason"])
                if row["metric"].endswith("_share"):
                    self.assertEqual(m["effectUnit"], "percentage_point")
                    if m["effectAvailable"]:
                        self.assertEqual(m["percentagePointChange"],
                                         (m["intervention"] - m["baseline"]) * 100.0)
                else:
                    self.assertIsNone(m["percentagePointChange"])

            # API and aggregate/CSV common year/group metrics
            metrics = aggregate["policyEffects"]["byYear"][1]["metrics"]
            self.assertEqual(metrics["total:government_tax"]["intervention"],
                             api["intervention"][2]["tax"]["value"])
            self.assertEqual(metrics["low:net_wealth_share"]["effect"],
                             api["policyEffects"]["current_group"][2]["groups"][0][
                                 "netWealthSharePp"]["effect"]["value"])
            self.assertEqual(api["policyEffects"]["current_group"][2]["groups"][0][
                "netWealthSharePp"]["effect"]["unit"], "percentage_point")

            # failed / missing export sample checks
            with self.assertRaises(ValueError):
                export_experiment_bundle(
                    directory, record=rec, households=self.h[:-1], accounts=self.a,
                    policy=policy, intervention_year=1, specs=[],
                )

        # replay request: requires external sample, reproduces the same result
        replay_resp = self.post("compare", self.payload(include_replay=True, output_level="full"))
        replay = replay_resp["replay"]
        self.assertNotIn("households", replay["request"])
        self.assertNotIn("cache", replay["request"])
        self.assertNotIn("track", replay["request"])
        self.assertNotIn("include_replay", replay["request"])
        self.assertTrue(replay["externalHouseholdsChecksum"])
        replay_payload = dict(replay["request"])
        replay_payload["households"] = self.data["households"]
        replay_payload["accounts"] = self.data["accounts"]
        again = self.run_post(replay_payload)
        self.assertEqual(again["baseline"], replay_resp["baseline"])
        self.assertEqual(again["intervention"], replay_resp["intervention"])
        err = self.error("compare", self.payload(include_replay=True, output_level="summary"))
        self.assertEqual(err["code"], "INVALID_EXPERIMENT")

    # ------------------------------------------------------------------
    # 10.1 summary / full output parity
    # ------------------------------------------------------------------
    def test_summary_full_parity(self):
        summary = self.run_post(self.payload(output_level="summary"))
        full = self.run_post(self.payload(output_level="full"))
        professional = self.run_post(self.payload(output_level="full", mode="professional"))
        self.assertEqual(summary["outputLevel"], "summary")
        self.assertEqual(full["outputLevel"], "full")
        self.assertEqual(strip_cache(full), strip_cache(professional))
        for scenario in ("baseline", "intervention"):
            self.assertEqual(len(summary[scenario]), 4)
            self.assertEqual(len(full[scenario]), 4)
            for y in range(4):
                self.assertEqual(summary[scenario][y]["year"], y)
                self.assertEqual(full[scenario][y]["year"], y)
                # every common frame scalar/Metric field equal
                for key in full[scenario][y]:
                    if key in ("charts", "inequality"):
                        continue
                    self.assertEqual(summary[scenario][y][key], full[scenario][y][key],
                                     (scenario, y, key))
                for key in ("income_gini_pretax", "income_gini_posttax", "wealth_gini"):
                    if y == 0:
                        self.assertEqual(summary[scenario][y]["inequality"],
                                         full[scenario][y]["inequality"])
                    else:
                        self.assertEqual(summary[scenario][y]["inequality"][key],
                                         full[scenario][y]["inequality"][key])
                for gs, gf in zip(summary[scenario][y]["groups"], full[scenario][y]["groups"]):
                    self.assertEqual(gs, gf, (scenario, y, gs.get("id")))
            self.assertNotIn("charts", summary[scenario][1])
            self.assertIn("charts", full[scenario][1])
            self.assertNotIn("income_share_by_group", summary[scenario][1]["inequality"])
            self.assertIn("income_share_by_group", full[scenario][1]["inequality"])
        self.assertEqual(summary["funding"], full["funding"])
        self.assertEqual(summary["diagnostics"], full["diagnostics"])
        self.assertEqual(summary["interpretation"]["items"], [
            i for i in full["interpretation"]["items"] if i["year"] == 3])
        self.assertNotIn("initial_group", summary["policyEffects"])
        self.assertIn("initial_group", full["policyEffects"])
        for ys, yf in zip(summary["policyEffects"]["current_group"],
                          full["policyEffects"]["current_group"]):
            for gs, gf in zip(ys["groups"], yf["groups"]):
                for key in ("group", "meanIncome", "netWealthSharePp", "meanNetWealth"):
                    self.assertEqual(gs[key], gf[key])
        self.assertEqual(summary["capabilities"], full["capabilities"])
        self.assertEqual(summary["cache"], "off")

    @resolved_in_412
    def test_p41_03_frontend_tax_capability_keys(self):
        """P41-03 regression: frontend tax0..4/tax0Limit..3Limit keys are supported."""
        meta = self.client.get("/api/parameters").json()
        supported = set(meta["capabilities"]["supportedParameters"])
        aliases = meta["capabilities"]["aliases"]
        for key in ("tax0", "tax1", "tax2", "tax3", "tax4", "tax0Limit", "tax1Limit",
                    "tax2Limit", "tax3Limit"):
            self.assertIn(key, supported)
        self.assertEqual(aliases["tax0"], "rates.0")
        self.assertEqual(aliases["tax4"], "rates.4")
        self.assertEqual(aliases["tax0Limit"], "thresholds.0")
        self.assertEqual(aliases["tax3Limit"], "thresholds.3")
        # capability keys correspond to actual controls whose values change results
        for control, index in (("tax0", 0), ("tax4", 4)):
            values = list(self.data["baseline"]["rates"])
            values[index] = values[index] - 0.01
            changed = self.run_post(self.payload(years=2, policy={"rates": values}))
            baseline = self.run_post(self.payload(years=2))
            self.assertNotEqual(changed["intervention"][2]["tax"],
                                baseline["intervention"][2]["tax"])
        for control, index, new_value in (("tax0Limit", 0, 31000.0),
                                          ("tax3Limit", 3, 150001.0)):
            values = list(self.data["baseline"]["thresholds"])
            values[index] = new_value
            changed = self.run_post(self.payload(years=2, policy={"thresholds": values}))
            baseline = self.run_post(self.payload(years=2))
            self.assertNotEqual(changed["intervention"][2]["tax"],
                                baseline["intervention"][2]["tax"])

    @unittest.skipUnless(HAS_412, "11db25a+ cross-output baseline cache reuse required")
    def test_cross_output_level_cache_isolation(self):
        cache.paths.clear()
        cache.responses.clear()
        # same baseline, different output levels: baseline path reused, responses isolated
        summary1 = self.run_post(self.payload(cache=True, output_level="summary"))
        self.assertEqual(summary1["cache"], "miss")
        self.assertNotIn("charts", summary1["baseline"][0])
        full1 = self.run_post(self.payload(cache=True, output_level="full"))
        self.assertEqual(full1["cache"], "hit")
        self.assertIn("charts", full1["baseline"][0])
        summary2 = self.run_post(self.payload(cache=True, output_level="summary"))
        self.assertEqual(summary2["cache"], "hit")
        self.assertNotIn("charts", summary2["baseline"][0])
        full2 = self.run_post(self.payload(cache=True, output_level="full"))
        self.assertEqual(full2["cache"], "hit")
        self.assertIn("charts", full2["baseline"][0])
        # common economic values remain identical on both display levels
        for scenario in ("baseline", "intervention"):
            for ys, yf in zip(summary1[scenario], full1[scenario]):
                for key in ("totalAssets", "totalNetWealthWan", "totalHouseholds", "tax", "donation",
                            "medicalTransfer", "charityTransfer", "socialSecurityFund",
                            "socialSecurityUse", "medicalBalance", "groups"):
                    self.assertEqual(ys[key], yf[key], (scenario, ys["year"], key))
        self.assertEqual(summary1["baseline"], summary2["baseline"])
        self.assertEqual(full1["baseline"], full2["baseline"])
        self.assertNotEqual(summary1["policyEffects"], full1["policyEffects"])
        # omitted default and explicit default normalize to the same baseline cache key
        cache.paths.clear()
        cache.responses.clear()
        omitted = self.run_post(self.payload(cache=True))
        explicit = self.run_post(self.payload(cache=True, output_level="full"))
        self.assertEqual(omitted["cache"], "miss")
        self.assertEqual(explicit["cache"], "hit")
        self.assertIn("charts", explicit["baseline"][0])
        # changing output level must not prevent baseline invalidation on baseline changes
        changed = self.run_post(self.payload(cache=True, output_level="summary", seed=43))
        self.assertEqual(changed["cache"], "miss")
        self.assertNotIn("charts", changed["baseline"][0])

    # ------------------------------------------------------------------
    # 10.2 response cache correctness and completeness
    # ------------------------------------------------------------------
    def test_cache_invalidation_and_eviction(self):
        base = self.payload(cache=True, output_level="full")
        first = self.run_post(base)
        self.assertEqual(first["cache"], "miss")
        second = self.run_post(base)
        self.assertEqual(second["cache"], "hit")
        self.assertEqual(strip_cache(first), strip_cache(second))

        # different policy can reuse the same baseline path, but must not reuse its response
        policy_reuse = self.payload(cache=True, output_level="full", policy={"intensity": 3.0})
        reused = self.run_post(policy_reuse)
        fresh_reused = self.run_post(dict(policy_reuse, cache=False))
        self.assertEqual(strip_cache(reused), strip_cache(fresh_reused))
        self.assertEqual(reused["baseline"], first["baseline"])
        self.assertNotEqual(reused["intervention"][2], first["intervention"][2])
        self.assertEqual(reused["cache"], "hit")

        # baseline-affecting changes must not reuse stale output
        baseline_changes = [
            ("seed", {"seed": 43}),
            ("sample", {"households": [dict(h, labor0=h["labor0"] + 1) if i == 0 else h
                                        for i, h in enumerate(self.data["households"])]}),
            ("weight", {"households": [dict(h, weight=h["weight"] + 0.5) if i == 0 else h
                                      for i, h in enumerate(self.data["households"])]}),
            ("people", {"households": [dict(h, people=h["people"] + 1) if i == 0 else h
                                      for i, h in enumerate(self.data["households"])]}),
            ("savings", {"households": [dict(h, savings=h["savings"] + 1) if i == 0 else h
                                       for i, h in enumerate(self.data["households"])]}),
            ("fixed_assets", {"households": [dict(h, fixed_assets=h["fixed_assets"] + 1) if i == 0 else h
                                             for i, h in enumerate(self.data["households"])]}),
            ("epsilon", {"households": [dict(h, epsilon=0.01) if i == 1 else h
                                       for i, h in enumerate(self.data["households"])]}),
            ("accounts", {"accounts": dict(self.data["accounts"], medical=1)}),
            ("baseline_rates", {"baseline": dict(self.data["baseline"],
                                                 rates=[0.05, 0.10, 0.20, 0.30, 0.36])}),
            ("baseline_threshold", {"baseline": dict(self.data["baseline"],
                                                     thresholds=[30000, 60000, 100000, 250000])}),
            ("baseline_donation", {"baseline": dict(self.data["baseline"], donation_yuan=600)}),
            ("consumption", {"baseline": dict(self.data["baseline"], spending_fraction=0.5)}),
            ("wealth_basis", {"baseline": dict(self.data["baseline"], wealth_basis="assets")}),
            ("years", {"years": 2}),
            ("grouping", {"grouping": {"mode": "fixed_threshold", "income_measure": "annual_income",
                                       "update_timing": "each_snapshot",
                                       "thresholds": [30000, 60000, 100000, 200000],
                                       "tie_method": "lower"},
                          "initial_incomes": {h["id"]: h["labor0"] for h in self.data["households"]}}),
        ]
        for label, override in baseline_changes:
            with self.subTest(case=label):
                payload = self.payload(**override)
                payload["cache"] = True
                changed = self.run_post(payload)
                fresh = self.run_post(dict(payload, cache=False))
                self.assertEqual(strip_cache(changed), strip_cache(fresh))
                self.assertEqual(changed["cache"], "miss")

        # response-only changes: output must differ / include requested sections, no stale reuse
        def fresh_and_cached(override, expect_section=None):
            req = self.payload(**override)
            req["cache"] = True
            changed = self.run_post(req)
            fresh = self.run_post(dict(req, cache=False))
            self.assertEqual(strip_cache(changed), strip_cache(fresh))
            if expect_section:
                self.assertIn(expect_section, changed)
            return changed

        policy_changed = fresh_and_cached({"policy": {"intensity": 3.0}})
        self.assertNotEqual(policy_changed["intervention"][2], first["intervention"][2])
        self.assertEqual(policy_changed["baseline"], first["baseline"])
        timing_changed = fresh_and_cached({"intervention_year": 2})
        self.assertNotEqual(timing_changed["intervention"][3], first["intervention"][3])
        summary = fresh_and_cached({"output_level": "summary"})
        self.assertEqual(summary["outputLevel"], "summary")
        tracked = fresh_and_cached({"track": [self.data["households"][0]["id"]]})
        self.assertIn("tracking", tracked)
        replayed = fresh_and_cached({"include_replay": True})
        self.assertIn("replay", replayed)

        # model version salience: changing service VERSION must miss both caches
        with patch("backend.service.VERSION", VERSION + "-audit"):
            version_req = self.payload(cache=True)
            versioned = self.run_post(version_req)
            fresh = self.run_post(dict(version_req, cache=False))
            self.assertEqual(strip_cache(versioned), strip_cache(fresh))
            self.assertEqual(versioned["cache"], "miss")

        # eviction: only 2 baseline paths; old response must not be returned after baseline eviction
        cache.paths.clear()
        cache.responses.clear()
        requests = [self.payload(cache=True, seed=100 + i) for i in range(3)]
        outputs = [self.run_post(req) for req in requests]
        self.assertEqual(len(cache.paths), 2)
        old = self.run_post(requests[0])
        fresh_old = self.run_post(dict(requests[0], cache=False))
        self.assertEqual(strip_cache(old), strip_cache(fresh_old))
        self.assertEqual(old["cache"], "miss")

        # response cache bound (4 entries) and caller mutation isolation
        cache.paths.clear()
        cache.responses.clear()
        for i in range(5):
            self.run_post(self.payload(cache=True, seed=200 + i))
        self.assertLessEqual(len(cache.responses), 4)
        self.assertLessEqual(sum(len(v[1]) for v in cache.responses.values()), 16 * 1024**2)
        mutable = self.run_post(self.payload(cache=True, seed=300))
        mutable["baseline"][0]["year"] = 999
        clean = self.run_post(self.payload(cache=True, seed=300))
        self.assertEqual(clean["baseline"][0]["year"], 0)

    # ------------------------------------------------------------------
    # 8 API and parameter permission audit
    # ------------------------------------------------------------------
    def test_api_permissions_contracts_and_errors(self):
        health = self.client.get("/api/health").json()
        meta = self.client.get("/api/parameters").json()
        self.assertEqual(health["parameterCapabilities"], meta["capabilities"])
        caps = meta["capabilities"]
        items = {item["key"]: item for item in meta["parameters"]}
        self.assertEqual(set(caps["policyFields"]), set(Changes.model_fields))
        self.assertTrue({"scenario", "strength", "amount", "intervention", "tax_rates",
                         "tax_thresholds"} <= set(caps["aliases"]))
        self.assertEqual(set(caps["outputLevels"]), {"summary", "full"})

        # seven endpoints
        simulate = self.post("simulate", self.base_payload(years=2))
        self.assertIn("single", simulate)
        compare_resp = self.run_post(self.payload(years=2))
        self.assertIn("baseline", compare_resp)
        batch_payload = self.base_payload(years=2, intervention_year=1,
                                         experiments=[{"id": "exp", "changes": {"intensity": 2.0}}])
        batch = self.post("experiments", batch_payload)
        self.assertEqual(len(batch["experiments"]), 1)
        interaction_payload = self.base_payload(years=2, intervention_year=1,
                                                secondary={"medical_standard": 3000.0},
                                                third={"intensity": 0.0})
        interaction = self.post("interaction", interaction_payload)
        self.assertIn("years", interaction)
        exported = self.client.post("/api/export", json=self.payload(years=2))
        self.assertEqual(exported.status_code, 200)
        self.assertEqual(exported.headers.get("content-type", "").split(";")[0],
                         "application/json")
        self.assertIn("baseline", exported.json())

        # model assumptions: baseline accepted and effective, policy rejected 422
        base_sf = self.run_post(self.payload(years=2, baseline=dict(
            self.data["baseline"], spending_fraction=0.5)))
        self.assertNotEqual(base_sf["baseline"][1]["totalNetWealth"],
                            compare_resp["baseline"][1]["totalNetWealth"])
        base_wb = self.run_post(self.payload(years=2, baseline=dict(
            self.data["baseline"], wealth_basis="assets")))
        self.assertNotEqual(base_wb["baseline"][1]["groups"][1]["propertyIncome"],
                            compare_resp["baseline"][1]["groups"][1]["propertyIncome"])
        for field, value in (("spending_fraction", 0.5), ("wealth_basis", "assets"),
                             ("donation_yuan", 600), ("intervention_year", 1)):
            err = self.error("compare", self.payload(policy={field: value}))
            self.assertIn(err["code"], {"UNSUPPORTED_POLICY", "INVALID_INPUT"})
        self.assertEqual(self.error("compare", self.payload(policy={"spending_fraction": 0.5}))["code"],
                         "UNSUPPORTED_POLICY")
        self.assertEqual(self.error("compare", self.payload(policy={"wealth_basis": "assets"}))["code"],
                         "UNSUPPORTED_POLICY")
        for key in ("baseline.spending_fraction", "baseline.wealth_basis",
                    "baseline.medical_standard", "baseline.donation_yuan"):
            self.assertEqual(items[key]["category"], "MODEL" if key in (
                "baseline.spending_fraction", "baseline.wealth_basis") else items[key]["category"])
            if key in ("baseline.spending_fraction", "baseline.wealth_basis"):
                self.assertFalse(items[key]["supportsIntervention"])
                self.assertIsNone(items[key]["policyPath"])
        for key in ("baseline.tax_base", "baseline.deduction", "baseline.medical_scope",
                    "baseline.donation_funding", "grouping.income_measure"):
            self.assertEqual(items[key]["category"], "READ_ONLY")
            self.assertFalse(items[key]["editable"])

        # policy levers actually change identifiable results
        baseline_intervention = compare_resp["intervention"]
        for field, value in (("rates", [0.05, 0.10, 0.20, 0.30, 0.40]),
                             ("thresholds", [30000, 60000, 100000, 250000]),
                             ("intensity", 0.0),
                             ("medical_standard", 3000.0),
                             ("medical_surplus", "redistribute_low"),
                             ("charity", "reserve")):
            changed = self.run_post(self.payload(years=2, policy={field: value}))
            self.assertNotEqual(changed["intervention"][1:], baseline_intervention[1:],
                                f"policy.{field} did not change results")
        baseline_donation = self.run_post(self.payload(years=2, baseline=dict(
            self.data["baseline"], donation_yuan=800)))
        self.assertNotEqual(baseline_donation["intervention"][1:], baseline_intervention[1:])

        # timing template formal contract and first-affected snapshot
        timing = next(t for t in meta["templates"] if t["id"] == "timing")
        self.assertEqual(timing["changes"], [])
        self.assertEqual(timing["topLevel"], ["intervention_year"])
        self.assertTrue(timing["requiresPolicy"])
        err = self.error("compare", self.payload(template="timing", policy={},
                                                 intervention_year=2))
        self.assertEqual(err["code"], "INVALID_EXPERIMENT")
        err = self.error("compare", self.payload(template="timing",
                                                 policy={"intervention_year": 2}))
        self.assertEqual(err["code"], "UNSUPPORTED_POLICY")
        moved = self.run_post(self.payload(years=4, template="timing",
                                           intervention_year=2, policy={"intensity": 2.0}))
        for y in range(0, 3):
            self.assertEqual(moved["baseline"][y], moved["intervention"][y])
        self.assertNotEqual(moved["baseline"][3], moved["intervention"][3])
        # invalid: switch at year 50 has no effect within 50 years
        at_end = self.run_post(self.payload(years=4, template="timing",
                                            intervention_year=4, policy={"intensity": 2.0}))
        self.assertEqual(at_end["baseline"], at_end["intervention"])

        # read-only / unknown fields cannot be smuggled through requests
        base_ro = self.payload(years=2)
        base_ro["baseline"] = dict(base_ro["baseline"], labor_growth=0.09)
        self.error("compare", base_ro)
        for field, value in (("tax_base", "other"), ("deduction", "other"),
                             ("medical_scope", "high"), ("donation_funding", "other")):
            bad = self.payload(years=2)
            bad["baseline"] = dict(bad["baseline"], **{field: value})
            self.error("compare", bad)
        # P41-04: baseline.medical_standard is fixed for compare but single-path
        # simulation has an explicit, separately declared sensitivity exception.
        med_meta = items["baseline.medical_standard"]
        self.assertFalse(med_meta["baselineEditable"])
        sim_base = self.base_payload(years=2)
        sim_base["baseline"] = dict(sim_base["baseline"], medical_standard=2000.0)
        sim_alt = self.client.post("/api/simulate", json=sim_base)
        self.assertEqual(sim_alt.status_code, 200)
        if HAS_412:
            self.assertTrue(med_meta["simulateBaselineEditable"])
        err = self.error("compare", self.payload(years=2, baseline=dict(
            self.data["baseline"], medical_standard=2000.0)))
        self.assertEqual(err["code"], "INVALID_EXPERIMENT")

        # OpenAPI schema and metadata must agree on policy vs model assumptions
        spec = self.client.get("/openapi.json").json()
        schemas = spec["components"]["schemas"]
        self.assertNotIn("spending_fraction", schemas["Changes"]["properties"])
        self.assertNotIn("wealth_basis", schemas["Changes"]["properties"])
        self.assertIn("spending_fraction", schemas["Settings"]["properties"])
        self.assertIn("wealth_basis", schemas["Settings"]["properties"])
        self.assertEqual(set(schemas["Changes"]["properties"]), set(Changes.model_fields))

        # Chinese error contract, recovery, and no leaked internal exception text
        bad_cases = [
            ("unknown", dict(self.payload(years=2), unexpected=1)),
            ("years", self.payload(years=51)),
            ("rates", self.payload(policy={"rates": [0.05] * 5})),
            ("bad_order", self.payload(policy={"rates": [0.2, 0.1, 0.3, 0.35, 0.4]})),
            ("negative", self.payload(policy={"intensity": -1})),
            ("bad_track", self.payload(track=["missing"])),
            ("households", self.payload(years=2, households=[])),
            ("missing", self.payload(years=2, baseline={k: v for k, v in self.data["baseline"].items()
                                                       if k != "rates"})),
            ("dynamic_no_incomes", self.payload(years=2, grouping={
                "mode": "fixed_threshold", "income_measure": "annual_income",
                "update_timing": "each_snapshot", "thresholds": [1, 2, 3, 4],
                "tie_method": "lower"})),
        ]
        for label, bad in bad_cases:
            with self.subTest(error=label):
                self.error("compare", bad)
            self.assertEqual(self.run_post(self.payload(years=2))["baseline"][0]["year"], 0)
        self.error("compare", self.payload(policy={"spending_fraction": 0.5}))
        # JSON media type / NaN / busy / health
        r = self.client.post("/api/compare", content="{}", headers={"content-type": "text/plain"})
        self.assertEqual(r.status_code, 415)
        r = self.client.post("/api/compare", content='{"years":NaN}',
                             headers={"content-type": "application/json"})
        self.assertEqual(r.status_code, 422)
        slot.acquire()
        try:
            self.assertEqual(self.error("compare", self.payload(years=2), 429)["code"], "BUSY")
            self.assertEqual(self.client.get("/api/health").status_code, 200)
        finally:
            slot.release()

        # internal exception text must never leak in the response (log is separate)
        with patch("backend.api.calculate", side_effect=RuntimeError("SECRET C:\\secret")):
            r = self.client.post("/api/compare", json=self.payload(years=2))
            self.assertEqual(r.status_code, 500)
            self.assertNotIn("SECRET", r.text)
            self.assertNotIn("secret", r.text.lower())
            self.assertEqual(r.json()["error"]["code"], "INTERNAL")
        with patch("backend.api.calculate", side_effect=ValueError("SECRET detail")):
            r = self.client.post("/api/compare", json=self.payload(years=2))
            self.assertEqual(r.status_code, 422)
            self.assertNotIn("SECRET", r.text)
            self.assertEqual(r.json()["error"]["code"], "INVALID_EXPERIMENT")
        # timeout path returns 504 Chinese error without leaking; background worker releases slot
        with patch("backend.api.asyncio.wait_for", side_effect=TimeoutError):
            r = self.client.post("/api/compare", json=self.payload(years=2))
            self.assertEqual(r.status_code, 504)
            self.assertEqual(r.json()["error"]["code"], "TIMEOUT")
        import time
        for _ in range(100):
            if slot.acquire(False):
                slot.release()
                break
            time.sleep(0.01)
        else:
            self.fail("worker slot was not released after timeout")

    # ------------------------------------------------------------------
    # 9 transmission fields and conservation
    # ------------------------------------------------------------------
    def test_transmission_fields_and_funds(self):
        ids = [h["id"] for h in self.data["households"]]
        response = self.run_post(self.payload(years=3, policy={"intensity": 2.0},
                                              track=ids, output_level="full"))
        weights = {h["id"]: h["weight"] for h in self.data["households"]}
        for scenario in ("baseline", "intervention"):
            frames = response[scenario]
            track = response["tracking"][scenario]
            # year 0: flows are unavailable and balances equal opening account
            for field in ("socialSecurityFund", "socialSecurityUse", "totalIncome"):
                metric = frames[0][field]
                self.assertFalse(metric["available"])
                self.assertIsNone(metric["value"])
                self.assertTrue(metric["reason"])
            self.assertEqual(frames[0]["medicalBalance"]["value"], self.data["accounts"]["medical"])
            for group in frames[0]["groups"]:
                self.assertFalse(group["taxableIncome"]["available"])
                self.assertFalse(group["effectiveTaxRate"]["available"])
                self.assertFalse(group["socialSecurityIncome"]["available"])
                self.assertFalse(group["propertyIncome"]["available"])
            for y in range(1, 4):
                frame = frames[y]
                flows = {hid: track[hid][y]["flows"] for hid in ids}
                group_sum = {g: [] for g in GROUPS}
                for h in self.data["households"]:
                    group_sum[track[h["id"]][y]["group"]].append(h["id"])
                self.assertAlmostEqual(
                    frame["socialSecurityFund"]["value"],
                    0.10 * frame["tax"]["value"], places=7)
                self.assertAlmostEqual(
                    frame["socialSecurityUse"]["value"],
                    math.fsum(weights[i] * flows[i]["medical"] for i in ids), places=7)
                self.assertAlmostEqual(
                    frame["medicalBalance"]["value"],
                    frames[y - 1]["medicalBalance"]["value"]
                    + frame["socialSecurityFund"]["value"]
                    - frame["socialSecurityUse"]["value"], places=7)
                for g, group in zip(GROUPS, frame["groups"]):
                    members = group_sum[g]
                    tax = math.fsum(weights[i] * flows[i]["tax"] for i in members)
                    income = math.fsum(weights[i] * flows[i]["income"] for i in members)
                    donation = math.fsum(weights[i] * flows[i]["donation"] for i in members)
                    medical = math.fsum(weights[i] * flows[i]["medical"] for i in members)
                    self.assertAlmostEqual(group["taxPaid"]["value"], tax, places=7)
                    self.assertAlmostEqual(group["incomeTotal"]["value"], income, places=7)
                    self.assertAlmostEqual(group["taxableIncome"]["value"],
                                           math.fsum(weights[i] * max(0.0, flows[i]["income"] - flows[i]["donation"])
                                                     for i in members), places=7)
                    if income > 0:
                        self.assertAlmostEqual(group["effectiveTaxRate"]["value"],
                                               group["taxPaid"]["value"] / group["incomeTotal"]["value"], places=9)
                    self.assertAlmostEqual(group["socialSecurityIncome"]["value"], medical, places=7)
                    self.assertFalse(group["socialSecurityFund"]["available"])
                    self.assertFalse(group["socialSecurityUse"]["available"])
                    # property income is already included in incomeTotal and equals income - labor
                    self.assertAlmostEqual(
                        group["propertyIncome"]["value"],
                        math.fsum(weights[i] * flows[i]["propertyIncome"] for i in members), places=7)
                    self.assertAlmostEqual(
                        group["propertyIncome"]["value"]
                        + math.fsum(weights[i] * flows[i]["labor"] for i in members),
                        income, places=7)
            # conservation: group totals reconcile with household flows and funding
            for y in range(1, 4):
                self.assertIsInstance(frames[y]["incomeSharesMeaningful"], bool)

    # ------------------------------------------------------------------
    # 9/12 grouping and three-chart data contract
    # ------------------------------------------------------------------
    def test_grouping_modes_three_charts_and_policy_eligibility(self):
        ids = [h["id"] for h in self.data["households"]]
        incomes = {h["id"]: h["labor0"] for h in self.data["households"]}
        configs = [
            {"mode": "fixed_initial", "income_measure": "annual_income",
             "update_timing": "each_snapshot"},
            {"mode": "fixed_threshold", "income_measure": "annual_income",
             "update_timing": "each_snapshot", "thresholds": [1, 2, 3, 4],
             "tie_method": "lower"},
            {"mode": "weighted_quantile", "income_measure": "annual_income",
             "update_timing": "each_snapshot",
             "target_shares": [0.2, 0.2, 0.2, 0.2, 0.2],
             "quantile_weight": "population", "tie_method": "upper"},
        ]
        responses = []
        for config in configs:
            resp = self.run_post(self.payload(years=3, grouping=config,
                                              initial_incomes=incomes,
                                              policy={"intensity": 2.0}))
            responses.append(resp)
            for scenario in ("baseline", "intervention"):
                self.assertEqual(len(resp[scenario]), 4)
                frame = resp[scenario][1]
                self.assertAlmostEqual(frame["totalNetWealthWan"] * 10000.0,
                                       frame["totalNetWealth"]["value"], places=5)
                self.assertAlmostEqual(
                    frame["totalPopulation"],
                    math.fsum(h["weight"] * h["people"] for h in self.data["households"]), places=7)
                self.assertAlmostEqual(frame["totalHouseholds"],
                                       math.fsum(h["weight"] for h in self.data["households"]), places=7)
                total_assets = math.fsum(g["grossAssetsWan"] for g in frame["groups"])
                self.assertAlmostEqual(frame["totalAssets"], total_assets, places=6)
                if frame["wealthSharesVisualizable"]:
                    self.assertAlmostEqual(math.fsum(g["wealthShare"] for g in frame["groups"]),
                                           1.0, places=8)
                self.assertEqual(len(frame["groups"]), 5)
        # stat grouping must not alter taxes, donations, medical flows or total incomes
        fixed, threshold, quantile = responses
        for scenario in ("baseline", "intervention"):
            for y in range(1, 4):
                for key in ("tax", "donation", "medicalTransfer", "totalIncome",
                            "totalNetWealth", "totalPopulation"):
                    self.assertEqual(fixed[scenario][y][key], threshold[scenario][y][key])
                    self.assertEqual(fixed[scenario][y][key], quantile[scenario][y][key])
        # fixed threshold tie diagnostics and empty groups
        tied = dict(configs[1], thresholds=[1, 2, 3, 4])
        tied_resp = self.run_post(self.payload(years=2, grouping=tied,
                                               initial_incomes={i: 2 for i in ids}))
        frame0 = tied_resp["baseline"][0]
        self.assertEqual(sum(g["population"] for g in frame0["groups"]), 11)
        self.assertEqual(len(frame0["grouping"]["emptyGroups"]), 4)
        self.assertEqual(frame0["grouping"]["ties"]["atThresholds"], [0, 5, 0, 0])
        # weighted_quantile grouping is flagged as target-shares-only, not natural classes
        qframe = quantile["baseline"][0]
        self.assertTrue(qframe["grouping"]["ties"]["targetSharesOnly"])

    def test_dynamic_grouping_export_scope(self):
        b = replace(self.b, donation_amount=DonationPolicy("constant_amount", {"amount": 500.0}))
        g = self.req.grouping.domain()
        # use a dynamic grouping record (fixed_threshold)
        from backend.grouping import GroupingConfig
        gdyn = GroupingConfig("fixed_threshold", "annual_income", "each_snapshot",
                              thresholds=(1.0, 2.0, 3.0, 4.0), tie_method="lower")
        rec = capture_experiment(experiment_id="dyn", name="动态", baseline=b,
                                 households=self.h, accounts=self.a, intervention_year=1,
                                 grouping=gdyn, seed=42, model_version="phase4.1.1")
        with tempfile.TemporaryDirectory() as directory:
            paths = export_experiment_bundle(
                directory, record=rec, households=self.h, accounts=self.a,
                policy=replace(b, intensity=2.0), intervention_year=1,
                specs=[],
                secondary_changes={}, third_changes={"intensity": 2.0},
            )
            aggregate = json.loads(paths["aggregate_results.json"].read_bytes())
            self.assertEqual(aggregate["metadata"]["grouping"]["mode"], "fixed_threshold")
            # Documented warning scope: initial groups only; current_group is API-only.
            self.assertEqual(aggregate["effectGrouping"], "initial")
            if HAS_412:
                self.assertIs(aggregate["currentGroupExported"], False)
                self.assertTrue(aggregate["groupingWarning"])
                self.assertIn("current_group", aggregate["groupingWarning"])
                with paths["policy_effects.csv"].open(encoding="utf-8-sig", newline="") as stream:
                    rows = list(csv.DictReader(stream))
                self.assertTrue(rows)
                for row in rows:
                    self.assertEqual(row["effectGrouping"], "initial")
                    self.assertEqual(row["currentGroupExported"], "false")
                    self.assertTrue(row["groupingWarning"])
                # explicit fixed membership is labelled external_fixed with the same warning
                group_of = {h.id: h.group for h in self.h}
                with tempfile.TemporaryDirectory() as directory2:
                    paths2 = export_experiment_bundle(
                        directory2, record=rec, households=self.h, accounts=self.a,
                        policy=replace(b, intensity=2.0), intervention_year=1,
                        specs=[], group_of=group_of,
                        secondary_changes={}, third_changes={"intensity": 2.0},
                    )
                    aggregate2 = json.loads(paths2["aggregate_results.json"].read_bytes())
                    self.assertEqual(aggregate2["effectGrouping"], "external_fixed")
                    self.assertIs(aggregate2["currentGroupExported"], False)
                    self.assertTrue(aggregate2["groupingWarning"])
                    with paths2["policy_effects.csv"].open(encoding="utf-8-sig", newline="") as stream:
                        rows2 = list(csv.DictReader(stream))
                    self.assertTrue(rows2)
                    self.assertTrue(all(r["effectGrouping"] == "external_fixed" for r in rows2))


_DELETE = object()

if __name__ == "__main__":
    unittest.main(verbosity=2)
