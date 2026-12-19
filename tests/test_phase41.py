"""Phase 4.1 契约、经济一致性与导出回归。"""

import csv
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.api import app, cache
from backend.experiment_store import DonationPolicy, capture_experiment, load_experiment
from backend.experiments import ExperimentSpec
from backend.exporters import export_experiment_bundle
from backend.interaction_analysis import (
    build_interaction_scenarios,
    interaction_from_paths,
    interaction_paths,
)
from backend.policy_analysis import analyze_policy
from backend.requests import Changes, Comparison
from backend.simulation import compare, simulate
from backend.statistics import Metric
from backend.units import changes


class Revision(unittest.TestCase):
    def setUp(self):
        cache.paths.clear()
        cache.responses.clear()
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.data = json.loads(
            (
                Path(__file__).resolve().parents[1] / "examples/phase4-test.json"
            ).read_bytes()
        )
        req = Comparison.model_validate(self.data)
        self.h, self.a, self.b = req.inputs()
        self.g = req.grouping.domain()

    def post(self, status=200, **kwargs):
        r = self.client.post("/api/compare", json=self.data | kwargs)
        self.assertEqual(r.status_code, status, r.text[:200])
        return r.json()

    def test_interaction_openings(self):
        h, a, b = self.h, self.a, self.b
        changeset = {
            "secondary_changes": {"medical_standard": 3000},
            "third_changes": {"intensity": 0},
        }
        paths = interaction_paths(h, a, b, intervention_year=0, **changeset)
        policies = build_interaction_scenarios(b, **changeset)

        def validate(p, configs=policies):
            return interaction_from_paths(
                p, baseline=b, policies=configs, intervention_year=0
            )

        self.assertEqual(len(validate(paths).years), 1)
        with self.assertRaisesRegex(ValueError, "实际使用"):
            validate(paths | {"S2": paths["S3"]})
        for name in ("S2", "S3", "S23"):
            row = paths[name][0]
            donor = row.households[-1]
            for broken in (
                replace(row, applied_rules=None),
                replace(
                    row,
                    accounts=replace(row.accounts, charity=row.accounts.charity + 1),
                ),
                replace(
                    row,
                    households=(
                        *row.households[:-1],
                        replace(donor, donation=donor.donation + 1),
                    ),
                ),
                replace(
                    row,
                    households=(
                        *row.households[:-1],
                        replace(donor, wealth=donor.wealth + 1),
                    ),
                ),
            ):
                with self.assertRaises(ValueError):
                    validate(paths | {name: (broken,)})
            validate(paths | {name: (replace(row, households=row.households[::-1]),)})
        for account in ("government", "medical", "charity"):
            with self.assertRaisesRegex(ValueError, "期初账户"):
                validate(
                    paths
                    | {"S2": simulate(h, replace(a, **{account: 1}), policies["S2"])}
                )
        for rows in [
            (
                replace(h[0], savings=h[1].savings),
                replace(h[1], savings=h[0].savings),
                *h[2:],
            ),
            (
                replace(h[0], savings=h[0].savings + 1),
                replace(h[1], savings=h[1].savings - 1),
                *h[2:],
            ),
            (replace(h[0], weight=9), *h[1:]),
            (replace(h[0], people=9), *h[1:]),
            (replace(h[0], fixed_assets=50), *h[1:]),
        ]:
            with self.assertRaisesRegex(ValueError, "初始家庭"):
                validate(paths | {"S2": simulate(rows, a, policies["S2"])})
        with self.assertRaisesRegex(ValueError, "联合方案"):
            validate(paths, policies | {"S23": b})

    def test_annual_effective_changes(self):
        b = replace(self.b, years=3)

        def diagnose(p):
            x, y = compare(self.h, self.a, b, p, intervention_year=1)
            return analyze_policy(
                self.h, self.a, x, y, b, p, intervention_year=1, grouping=self.g
            ).diagnostics

        schedule = {y: b.rules.thresholds for y in range(1, 4)}
        same = replace(
            b,
            tax_threshold_schedule=schedule,
            donation_amount=lambda h, t: [500, 500, 500][t],
        )
        self.assertFalse(diagnose(same))
        for field, value in [
            ("donation_amount", lambda h, t: {"4": [500, 500, 1000]}[h.id][t]),
            ("tax_threshold_schedule", schedule | {3: (30000, 60000, 100000, 250000)}),
        ]:
            findings = diagnose(replace(b, **{field: value}))
            rows = [r for r in findings if r.code == "parameter_changed"]
            self.assertEqual(
                [(r.year, r.evidence["parameters"]) for r in rows], [(3, [field])]
            )
            if field.startswith("tax"):
                self.assertFalse(rows[0].evidence["resultChanged"])

    def test_effect_rows_and_replay(self):
        b = replace(
            self.b, donation_amount=DonationPolicy("constant_amount", {"amount": 500})
        )
        record = capture_experiment(
            experiment_id="case",
            name="测试",
            baseline=b,
            households=self.h,
            accounts=self.a,
            intervention_year=0,
            grouping=replace(
                self.g,
                mode="fixed_threshold",
                thresholds=(1, 2, 3, 4),
                tie_method="lower",
            ),
            seed=42,
            model_version="test",
        )
        with tempfile.TemporaryDirectory() as d:
            paths = export_experiment_bundle(
                d,
                record=record,
                households=self.h,
                accounts=self.a,
                policy=replace(b, intensity=2),
                intervention_year=0,
                specs=[ExperimentSpec("a", "a", {"intensity": 2})],
                secondary_changes={},
                third_changes={"intensity": 2},
            )
            saved = load_experiment(paths["experiment_config.json"])
            self.assertEqual(saved.rerun(self.h, self.a), simulate(self.h, self.a, b))
            data = json.loads(paths["aggregate_results.json"].read_bytes())
            self.assertEqual(data["initialSample"]["weightedPopulation"], 11)
            metrics = data["policyEffects"]["byYear"][0]["metrics"]
            with paths["policy_effects.csv"].open(
                encoding="utf-8-sig", newline=""
            ) as stream:
                rows = list(csv.DictReader(stream))
            self.assertFalse(data["currentGroupExported"])
            self.assertTrue(data["groupingWarning"])
            self.assertEqual(data["effectGrouping"], "initial")
            self.assertTrue(
                all(
                    row["currentGroupExported"] == "false"
                    and row["effectGrouping"] == "initial"
                    for row in rows
                )
            )
            self.assertEqual(len(metrics), len(rows))
            for row in rows:
                m = metrics[row["metric"]]
                for k in (
                    "baseline",
                    "intervention",
                    "effect",
                    "absoluteChange",
                    "relativeChange",
                    "percentagePointChange",
                ):
                    self.assertEqual(float(row[k]) if row[k] else None, m[k])
                self.assertEqual(row["effectUnit"], m["effectUnit"])
                if m["effectAvailable"]:
                    self.assertEqual(
                        m["absoluteChange"], m["intervention"] - m["baseline"]
                    )
            out = self.post()
            self.assertEqual(
                metrics["total:government_tax"]["intervention"],
                out["intervention"][1]["tax"]["value"],
            )
            self.assertEqual(
                metrics["low:net_wealth_share"]["effect"],
                out["policyEffects"]["current_group"][1]["groups"][0][
                    "netWealthSharePp"
                ]["effect"]["value"],
            )

    def test_relative(self):
        for v in (-1, 0):
            r = changes(Metric(v, "CNY"), Metric(1, "CNY"), False)
            self.assertIsNone(r["relativeChange"])
            self.assertTrue(r["relativeReason"])
        r = changes(Metric(0.25, "ratio"), Metric(0.5, "ratio"), True)
        self.assertEqual((r["percentagePointChange"], r["relativeChange"]), (25, 1))

    def test_capabilities_and_model_scope(self):
        meta = self.client.get("/api/parameters").json()
        caps = meta["capabilities"]
        self.assertEqual(
            self.client.get("/api/health").json()["parameterCapabilities"], caps
        )
        self.assertEqual(caps, self.post()["capabilities"])
        self.assertEqual(set(caps["policyFields"]), set(Changes.model_fields))
        self.assertEqual(
            next(t for t in meta["templates"] if t["id"] == "timing")["topLevel"],
            ["intervention_year"],
        )
        for field, value in (("wealth_basis", "assets"), ("spending_fraction", 0.3)):
            item = next(
                i for i in meta["parameters"] if i["key"] == "baseline." + field
            )
            self.assertEqual(item["category"], "MODEL")
            self.assertFalse(item["supportsIntervention"])
            self.assertEqual(
                self.post(422, policy={field: value})["error"]["code"],
                "UNSUPPORTED_POLICY",
            )
            data = self.post(baseline=self.data["baseline"] | {field: value}, policy={})
            self.assertEqual(data["baseline"], data["intervention"])
            self.assertNotEqual(data["baseline"], self.post()["baseline"])

    def test_errors(self):
        for change, code in [
            (
                {"policy": {"rates": [0.05, 0.05, 0.2, 0.3, 0.35]}},
                "INVALID_TAX_RATE_ORDER",
            ),
            (
                {"policy": {"rates": [0.05, 0.1, 0.2, 0.3, 0.45]}},
                "INVALID_TAX_RATE_RANGE",
            ),
            ({"policy": {"thresholds": [1, 1, 2, 3]}}, "INVALID_THRESHOLDS"),
            ({"intervention_year": 2}, "INVALID_YEAR"),
            ({"households": []}, "INVALID_HOUSEHOLD_COUNT"),
            ({"baseline": {}}, "MISSING_PARAMETER"),
            ({"grouping": {}}, "INVALID_GROUPING"),
            (
                {"households": [dict(self.data["households"][0], epsilon=0.2)]},
                "INVALID_DEBT",
            ),
            (
                {"baseline": dict(self.data["baseline"], spending_fraction=1.1)},
                "INVALID_CONSUMPTION",
            ),
            ({"template": "timing", "policy": {}}, "INVALID_EXPERIMENT"),
        ]:
            issue = self.post(422, **change)["error"]
            self.assertEqual(issue["code"], code)
            self.assertTrue(issue["field"] and issue["message"])
        with patch("backend.api.calculate", side_effect=ValueError("SECRET/path")):
            self.assertNotIn("SECRET", str(self.post(422)))

    def test_timing(self):
        for switch in (0, 1, 14, 15, 49, 50):
            data = self.post(
                years=50,
                intervention_year=switch,
                template="timing",
                output_level="summary",
            )
            first = next(
                (
                    i
                    for i, (x, y) in enumerate(
                        zip(data["baseline"], data["intervention"])
                    )
                    if x != y
                ),
                None,
            )
            self.assertEqual(first, switch + 1 if switch < 50 else None)

    def test_levels_and_cache(self):
        small = self.post(output_level="summary", cache=True)
        full = self.post(output_level="full", cache=True)
        self.assertEqual((small["cache"], full["cache"]), ("miss", "hit"))
        self.assertEqual(
            self.post(cache=True, mode="ordinary", track=[])["cache"], "hit"
        )
        self.assertIn("charts", full["baseline"][0])
        with patch("backend.api.calculate", side_effect=AssertionError):
            self.assertEqual(
                self.post(output_level="summary", cache=True), small | {"cache": "hit"}
            )
        self.assertNotIn("charts", small["baseline"][0])
        for key in ("baseline", "intervention"):
            for f, g in zip(full[key], small[key], strict=True):
                self.assertEqual(f["groups"], g["groups"])
                for metric in g["inequality"]:
                    self.assertEqual(f["inequality"][metric], g["inequality"][metric])
        self.assertEqual(
            self.post(cache=True, output_level="summary", seed=11)["cache"], "miss"
        )

    def test_replay_and_channels(self):
        data = self.post(include_replay=True)
        again = self.post(**data["replay"]["request"])
        self.assertEqual(data["intervention"], again["intervention"])
        self.assertNotIn("households", data["replay"]["request"])
        f = data["baseline"][1]
        self.assertAlmostEqual(
            f["socialSecurityFund"]["value"], f["tax"]["value"] * 0.1
        )
        self.assertAlmostEqual(
            f["socialSecurityUse"]["value"] + f["medicalBalance"]["value"],
            f["socialSecurityFund"]["value"],
        )
        g = f["groups"][-1]
        self.assertEqual(g["taxableIncome"]["value"], g["incomeTotal"]["value"] - 500)
        self.assertEqual(
            g["effectiveTaxRate"]["value"],
            g["taxPaid"]["value"] / g["incomeTotal"]["value"],
        )
        self.assertAlmostEqual(
            g["propertyIncome"]["value"], g["incomeTotal"]["value"] - self.h[-1].labor0
        )
        self.assertIsNone(g["socialSecurityUse"]["value"])

    def test_tied_thresholds(self):
        g = dict(
            self.data["grouping"],
            mode="fixed_threshold",
            thresholds=[1, 2, 3, 4],
            tie_method="lower",
        )
        f = self.post(initial_incomes={h.id: 2 for h in self.h}, grouping=g)[
            "baseline"
        ][0]
        self.assertEqual(f["grouping"]["ties"]["atThresholds"], [0, 5, 0, 0])
        self.assertEqual(len(f["grouping"]["emptyGroups"]), 4)
        self.assertEqual(sum(x["population"] for x in f["groups"]), 11)

    def test_diagnostics_reuse_realized_donor_bases(self):
        calls = [0, 0]

        def donor(index):
            def amount(h, t):
                calls[index] += 1
                return 500 + index

            return amount

        b = replace(self.b, years=3, donation_amount=donor(0))
        p = replace(b, donation_amount=donor(1))
        x, y = compare(self.h, self.a, b, p, intervention_year=1)
        report = analyze_policy(
            self.h, self.a, x, y, b, p, intervention_year=1, grouping=self.g
        )
        self.assertEqual(calls, [3, 2])
        self.assertEqual(
            [d.year for d in report.diagnostics if d.code == "parameter_changed"],
            [2, 3],
        )

    def test_tax_control_aliases_and_simulation_scope(self):
        meta = self.client.get("/api/parameters").json()
        for key, n, suffix in (("rates", 5, ""), ("thresholds", 4, "Limit")):
            for i in range(n):
                alias = f"tax{i}{suffix}"
                self.assertIn(alias, meta["capabilities"]["supportedParameters"])
                self.assertEqual(meta["capabilities"]["aliases"][alias], f"{key}.{i}")
            values = self.data["baseline"][key].copy()
            values[0] *= 0.8
            x = self.post(policy={key: values})
            self.assertNotEqual(x["baseline"][1]["tax"], x["intervention"][1]["tax"])
        standard = next(
            x for x in meta["parameters"] if x["key"] == "baseline.medical_standard"
        )
        self.assertTrue(standard["simulateBaselineEditable"])
        self.assertFalse(standard["baselineEditable"])
        baseline = dict(self.data["baseline"], medical_standard=2000)
        self.post(422, baseline=baseline)
        body = {
            k: v
            for k, v in self.data.items()
            if k not in ("policy", "intervention_year")
        }
        self.assertEqual(
            self.client.post(
                "/api/simulate", json=body | {"baseline": baseline}
            ).status_code,
            200,
        )
