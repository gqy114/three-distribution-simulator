"""P42 交付回归。使用回环 HTTP 和独立现金流核算。"""

import json
import socket
import time
import unittest
from dataclasses import replace
from math import fsum
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch
from urllib.request import Request, urlopen

import uvicorn
from fastapi.testclient import TestClient

from backend import api
from backend.candidate import property_income
from backend.experiment_store import (
    capture_experiment,
    load_experiment,
    save_experiment,
)
from backend.requests import Comparison, Options
from backend.service import Baselines
from backend.simulation import simulate
from scripts.phase42_experiments import cases


class FinalAudit(unittest.TestCase):
    def setUp(self):
        self.data = cases()["teacher_recommended_candidate"]
        self.data.update(years=3, intervention_year=1)
        self.base = self.data["baseline"]
        self.c = self.base["candidate"]
        self.client = TestClient(api.app)

    def test_separate_basis_without_candidate(self):
        legacy = cases()["legacy_baseline"]
        legacy.update(years=2, intervention_year=1)
        for basis in ("net_wealth", "fixed_assets", "gross_assets", "net", "assets"):
            legacy["baseline"]["wealth_basis"] = basis
            result = self.client.post("/api/compare", json=legacy)
            self.assertEqual(result.status_code, 200)
            payload = result.json()
            self.assertNotIn("behavior", payload["baseline"][1])
            self.assertEqual(payload["metadata"]["wealthBasis"], basis)
            self.assertEqual(bool(payload["metadata"]["warnings"]), basis == "net")
            h, a, b = Comparison.model_validate(legacy).inputs()
            r = simulate(h, a, b)[0].households[1]
            k = h[1]
            expected = {
                "net": k.savings + k.fixed_assets - 0.3 * k.fixed_assets,
                "net_wealth": k.savings + k.fixed_assets - 0.3 * k.fixed_assets,
                "assets": k.savings + k.fixed_assets,
                "gross_assets": k.savings + k.fixed_assets,
                "fixed_assets": k.fixed_assets,
            }
            self.assertAlmostEqual(r.income, k.labor0 + 0.02 * expected[basis])
        self.assertEqual(property_income(0, 0, 100, "net"), -2)
        self.assertEqual(property_income(0, 0, 100, "net_wealth"), 0)

    def test_candidate_required(self):
        for name, field in Options.model_fields.items():
            if field.is_required():
                with self.subTest(field=name):
                    self.base["candidate"] = {
                        k: v for k, v in self.c.items() if k != name
                    }
                    resp = self.client.post("/api/compare", json=self.data)
                    self.assertEqual(resp.status_code, 422)
                    issue = resp.json()["error"]
                    self.assertEqual(issue["field"], "baseline.candidate." + name)
                    self.assertEqual(issue["code"], "MISSING_PARAMETER")
                    self.assertIn("必填", issue["message"])
                    if name == "exemption_growth":
                        self.assertIn("0", issue["message"])
                        self.assertNotIn("序列", issue["message"])

    def test_candidate_invalid(self):
        for field, value in [
            ("exemption_growth", None),
            ("tax_growth", -1),
            ("exemption_growth", -1),
            ("exemption_schedule", [1]),
            ("capital_tax_rate", 2),
            ("priority", "bad"),
            ("minimum_consumption", -1),
            ("allow_savings_drawdown", 1),
            ("donation_base_rate", 1.1),
        ]:
            with self.subTest(field=field):
                self.base["candidate"] = dict(self.c, **{field: value})
                res = self.client.post("/api/compare", json=self.data)
                self.assertEqual(res.status_code, 422)
                self.assertEqual(
                    res.json()["error"]["field"], "baseline.candidate." + field
                )
        self.base["candidate"] = dict(self.c, tax_growth=0.01)
        self.data["policy"] = {"tax_threshold_schedule": [self.base["thresholds"]] * 3}
        self.assertEqual(
            self.client.post("/api/compare", json=self.data).json()["error"]["field"],
            "baseline.candidate.tax_growth",
        )

    def test_metadata_no_automatic_defaults(self):
        params = {
            p["key"]: p for p in self.client.get("/api/parameters").json()["parameters"]
        }
        contract = self.client.get("/api/parameters").json()["capabilities"]
        self.assertEqual(contract["candidateBehavior"]["summary"], ["frame", "groups"])
        self.assertIn("groups", contract["candidateBehavior"]["full"])
        self.assertEqual(contract["recommendedUsage"], "display_only")
        self.assertFalse(params["baseline.tax_base"]["editable"])
        self.assertTrue(params["baseline.tax_base"]["candidateOverride"]["editable"])
        self.assertFalse(params["baseline.wealth_basis"]["requiresCandidate"])
        self.assertNotIn("net", params["baseline.wealth_basis"]["ordinaryOptions"])
        for key, item in params.items():
            if key.startswith("baseline.candidate."):
                self.assertIsNone(item["defaultValue"])
                self.assertFalse(item["supportsIntervention"])
                self.assertEqual(
                    item["requiredWhenCandidate"],
                    Options.model_fields[key.split(".")[-1]].is_required(),
                )
            if "referenceOnly" in item:
                self.assertIsNone(item["defaultValue"])
                self.assertFalse(item["autoApplyRecommendation"])
                self.assertIsNotNone(item["recommended"])
                self.assertEqual(item["referenceOnly"]["usage"], "display_only")

    def test_annual_reconciliation_independent(self):
        self.data.update(
            years=50, accounts={"government": 137, "medical": 821, "charity": 67}
        )
        for x, w in zip(self.data["households"], [1.5, 4, 2.25, 1, 0.75], strict=True):
            x["weight"] = w
        for priority in ("basic_first", "donation_first"):
            self.c["priority"] = priority
            sample, opening, scenario = Comparison.model_validate(self.data).inputs()
            for result in simulate(sample, opening, scenario):
                rows = result.households
                tax = fsum(r.household.weight * r.tax for r in rows)
                gifts = fsum(r.household.weight * r.donation for r in rows)
                med = fsum(r.household.weight * r.medical for r in rows)
                paid = fsum(r.household.weight * r.charity for r in rows)
                self.assertAlmostEqual(
                    med, min(1500 * 1.5, opening.medical + 0.1 * tax), places=6
                )
                self.assertAlmostEqual(gifts + opening.charity, paid, places=6)
                end = result.accounts
                self.assertAlmostEqual(
                    end.government, opening.government + 0.9 * tax, places=6
                )
                self.assertAlmostEqual(
                    end.medical, opening.medical + 0.1 * tax - med, places=6
                )
                self.assertEqual(end.charity, 0)
                change = fsum(
                    (r.household.savings - h.savings) * h.weight
                    for r, h in zip(rows, sample, strict=True)
                )
                outside = fsum(
                    (r.income - r.consumption) * r.household.weight for r in rows
                )
                self.assertAlmostEqual(
                    change + end.total - opening.total, outside, places=6
                )
                for r, h in zip(rows, sample, strict=True):
                    self.assertAlmostEqual(
                        r.household.savings,
                        h.savings
                        + r.income
                        - r.tax
                        - r.donation
                        + r.medical
                        + r.charity
                        - r.consumption,
                        places=6,
                    )
                sample = tuple(r.household for r in rows)
                opening = end

    def test_replay_and_changed_inputs(self):
        h, a, b = Comparison.model_validate(self.data).inputs()
        record = capture_experiment(
            experiment_id="test",
            name="test",
            baseline=b,
            households=h,
            accounts=a,
            intervention_year=1,
        )
        with TemporaryDirectory() as folder:
            file = save_experiment(record, Path(folder) / "case.json")
            loaded = load_experiment(file)
            self.assertEqual(loaded.rerun(h, a), simulate(h, a, b))
            with self.assertRaises(ValueError):
                loaded.rerun((replace(h[0], labor0=h[0].labor0 + 1), *h[1:]), a)
            with self.assertRaises(ValueError):
                loaded.rerun(h, replace(a, government=1))
            data = json.loads(file.read_bytes())
            data["rules"]["candidate"]["minimum_consumption"] += 1
            file.write_text(json.dumps(data), encoding="utf8")
            with self.assertRaisesRegex(ValueError, "摘要"):
                load_experiment(file)
            # 7183195 存档没有配置摘要，仍可读取。
            data["rules"]["candidate"]["minimum_consumption"] -= 1
            data["modelVersion"] = "phase4.2"
            data["outputSummary"].pop("configurationChecksum")
            data["outputSummary"].pop("implementationVersion")
            file.write_text(json.dumps(data), encoding="utf8")
            self.assertEqual(load_experiment(file).rerun(h, a), simulate(h, a, b))

    def test_real_http_cache_and_shared_prefix(self):
        with socket.socket() as sock, patch.object(api, "cache", Baselines()):
            sock.bind(("127.0.0.1", 0))
            url = f"http://127.0.0.1:{sock.getsockname()[1]}/api/compare"
            server = uvicorn.Server(uvicorn.Config(api.app, log_level="error"))
            thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
            thread.start()
            try:
                for _ in range(200):
                    if server.started:
                        break
                    time.sleep(0.025)
                self.assertTrue(server.started)

                def send(data, level):
                    payload = dict(
                        data,
                        cache=True,
                        output_level=level,
                        years=3,
                        intervention_year=1,
                    )
                    request = Request(
                        url,
                        json.dumps(payload).encode(),
                        {"Content-Type": "application/json"},
                    )
                    with urlopen(request, timeout=15) as response:
                        raw = response.read()
                    return json.loads(raw), len(raw)

                for data in (cases()["legacy_baseline"], self.data):
                    small, size = send(data, "summary")
                    full, large = send(data, "full")
                    self.assertEqual((small["cache"], full["cache"]), ("miss", "hit"))
                    self.assertGreater(large, size)
                    self.assertEqual(small["baseline"][:2], small["intervention"][:2])
                    self.assertFalse(small["baseline"][0]["totalIncome"]["available"])
                    self.assertEqual(
                        small["baseline"][1].get("behavior"),
                        full["baseline"][1].get("behavior"),
                    )
                    for level, expected in (("full", full), ("summary", small)):
                        hit, _ = send(data, level)
                        self.assertEqual(hit, dict(expected, cache="hit"))
                self.c["minimum_consumption"] = 1
                changed, _ = send(self.data, "summary")
                self.assertEqual(changed["cache"], "miss")
                self.assertNotEqual(
                    small["baseline"][1]["behavior"], changed["baseline"][1]["behavior"]
                )
            finally:
                server.should_exit = True
                thread.join(10)
