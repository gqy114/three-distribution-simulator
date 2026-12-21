"""Phase 4.2.1 契约、并发和独立对账。"""

import asyncio
import json
import socket
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from math import fsum
from pathlib import Path
from threading import Event, Thread
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import uvicorn
from fastapi.testclient import TestClient

from backend import api, simulation
from backend.requests import Comparison
from backend.service import Baselines, calculate
from backend.vector import audit
from scripts.phase421_bench import payload

ROOT = Path(__file__).resolve().parents[1]


def request(n=100, years=4):
    data = payload(ROOT, n, years, True)
    data["output_level"] = "summary"
    for index, h in enumerate(data["households"]):
        h["weight"] = (index % 5 + 1) / 3
    return data


class Contract(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(api.app)

    def test_group_identity(self):
        for n in (5, 100):
            data = request(n)
            for mode in ("fixed_initial", "fixed_threshold"):
                if mode != "fixed_initial":
                    data["grouping"].update(
                        mode=mode,
                        tie_method="upper",
                        thresholds=[50000, 85000, 120000, 160000],
                    )
                    data["initial_incomes"] = {
                        h["id"]: h["labor0"] for h in data["households"]
                    }
                small, large = [
                    calculate(
                        Comparison.model_validate(dict(data, output_level=level)),
                        Baselines(),
                    )
                    for level in ("summary", "full")
                ]
                for name in ("baseline", "intervention"):
                    self.assertFalse(small[name][0]["behaviorAvailable"])
                    for frame, full in zip(
                        small[name][1:], large[name][1:], strict=True
                    ):
                        self.assertEqual(frame["behavior"], full["behavior"])
                        self.assertNotIn("charts", frame)
                        for group, detailed in zip(
                            frame["groups"], full["groups"], strict=True
                        ):
                            self.assertEqual(len(group["behavior"]), 11)
                            for key, value in group["behavior"].items():
                                self.assertEqual(value, detailed["behavior"][key])
                        for key in frame["groups"][0]["behavior"]:
                            self.assertAlmostEqual(
                                fsum(
                                    g["behavior"][key]["value"] for g in frame["groups"]
                                ),
                                frame["behavior"][key]["value"],
                                places=6,
                            )

    def test_legacy_replay_and_wealth_sign(self):
        old = payload(ROOT, 100, 4, False)
        old.update(include_replay=True, output_level="full")
        old["baseline"]["wealth_basis"] = "net"
        original = self.client.post("/api/compare", json=old).json()
        restored = dict(original["replay"]["request"], households=old["households"])
        repeat = self.client.post("/api/compare", json=restored).json()
        self.assertEqual(repeat["baseline"], original["baseline"])
        self.assertEqual(repeat["intervention"], original["intervention"])
        self.assertTrue(repeat["metadata"]["warnings"])
        self.assertNotIn("candidate", restored["baseline"])
        restored["baseline"]["wealth_basis"] = "net_wealth"
        standalone = self.client.post("/api/compare", json=restored)
        self.assertEqual(standalone.status_code, 200)
        self.assertFalse(standalone.json()["metadata"]["warnings"])
        self.assertFalse(standalone.json()["baseline"][1]["behaviorAvailable"])

    def test_minimal_options(self):
        data = request(5)
        b = data["baseline"]
        b["donation_yuan"] = 500
        b["tax_base"] = "primary_income"
        for config in (
            dict(tax_growth=0.01),
            dict(
                minimum_consumption=10000,
                allow_savings_drawdown=True,
                priority="basic_first",
            ),
            dict(donation_base_rate=0.05),
        ):
            b["candidate"] = config
            if "donation_base_rate" in config:
                b.pop("donation_yuan")
            self.assertEqual(
                self.client.post("/api/compare", json=data).status_code, 200
            )
        b["donation_yuan"] = 500
        b["tax_base"] = "labor_only"
        b["candidate"] = dict(
            exemption=60000, exemption_unit="household_year", deduction_basis="labor"
        )
        self.assertEqual(self.client.post("/api/compare", json=data).status_code, 200)
        b["tax_base"] = "labor_capital"
        for k, v in (
            ("capital_tax_rate", 0.2),
            ("exemption_growth", 0.01),
            ("minimum_consumption", 20000),
        ):
            if k == "exemption_growth":
                b["candidate"]["exemption_indexed"] = True
            if k == "minimum_consumption":
                b["candidate"].update(
                    priority="donation_first", allow_savings_drawdown=False
                )
            resp = self.client.post("/api/compare", json=data)
            self.assertEqual(resp.status_code, 422)
            self.assertEqual(resp.json()["error"]["field"], "baseline.candidate." + k)
            b["candidate"][k] = v
        self.assertEqual(self.client.post("/api/compare", json=data).status_code, 200)

    def test_schema_metadata(self):
        params = self.client.get("/api/parameters").json()
        health = self.client.get("/api/health").json()
        self.assertEqual(params["capabilities"], health["parameterCapabilities"])
        schema = self.client.get("/openapi.json").json()["components"]["schemas"]
        self.assertNotIn("exemption_growth", schema["Options"].get("required", []))
        for item in params["parameters"]:
            if item["key"].startswith("baseline.candidate."):
                self.assertIsNone(item["defaultValue"])
                self.assertIsNone(item["currentValue"])
                self.assertFalse(item["autoApplyRecommendation"])
                self.assertEqual(item["recommendedValue"], item.get("recommended"))
                self.assertIn(
                    item["key"].split(".")[-1], schema["Options"]["properties"]
                )
        example = json.loads((ROOT / "examples/phase421-request.json").read_bytes())
        self.assertEqual(
            self.client.post("/api/compare", json=example).status_code, 200
        )

    def test_scalar_equivalence_and_prefix(self):
        for variant in (
            "standard",
            "basic",
            "indexed",
            "no_low",
            "capital_free",
            "high",
            "exhausted",
            "variable",
        ):
            d = request()
            b = d["baseline"]
            c = b["candidate"]
            if variant == "basic":
                c.update(priority="basic_first", minimum_consumption=150000)
            if variant == "indexed":
                c.update(tax_growth=0.05, exemption_growth=0.02)
            if variant == "no_low":
                d["households"] = [
                    h for h in d["households"] if h["group"] != "low"
                ] + [
                    dict(h, id="x" + h["id"], group="mid")
                    for h in d["households"]
                    if h["group"] == "low"
                ]
            if variant == "capital_free":
                b["tax_base"] = "labor_only"
                c["capital_tax_rate"] = 0
            if variant == "high":
                b["intensity"] = 100
            if variant == "exhausted":
                c["minimum_consumption"] = 1e6
            if variant == "variable":
                b["tax_threshold_schedule"] = [
                    [x + i for x in b["thresholds"]] for i in range(4)
                ]
                c["exemption_schedule"] = [0, 1, 10, 20]
            req = Comparison.model_validate(d)
            h, a, base = req.inputs()
            with patch("backend.simulation.bulk_eligible", return_value=False):
                reference = calculate(req, Baselines())
                rows = simulation.simulate(h, a, base)
            self.assertEqual(calculate(req, Baselines()), reference)
            self.assertEqual(simulation.simulate(h, a, base), rows)
            first, second = simulation.compare(
                h, a, base, replace(base, intensity=2), intervention_year=1
            )
            self.assertIs(first[0], second[0])
            self.assertIsNot(
                first[1].households[0].household, second[1].households[0].household
            )

    def test_vector_audit_rejects_corruption(self):
        h, a, s = Comparison.model_validate(request()).inputs()
        year = simulation._policy_path(h, a, s, s, 0, packed=True)[0]
        fields = dict(year.households.fields)
        with self.assertRaises(ValueError):
            fields["tax"][0] = 10
        for k in ("tax", "donation"):
            broken = dict(fields)
            broken[k] = broken[k] + 1
            with self.assertRaises(ArithmeticError):
                audit(
                    year.households.sample,
                    broken,
                    a,
                    year.accounts,
                    s.rules,
                    s.rules.thresholds,
                    s.rates,
                )

    def test_cross_configuration_cache(self):
        cache = Baselines()
        data = request()
        data.update(cache=True)

        def send():
            return calculate(Comparison.model_validate(data), cache)

        self.assertEqual(send()["cache"], "miss")
        data["policy"]["intensity"] = 4
        self.assertEqual(send()["cache"], "hit")
        data.update(track=["4"], output_level="full")
        detailed = send()
        self.assertEqual(detailed["cache"], "hit")
        self.assertEqual(list(detailed["tracking"]["baseline"]), ["4"])
        data["baseline"]["spending_fraction"] = 0.3
        self.assertEqual(send()["cache"], "miss")
        data["baseline"]["candidate"]["minimum_consumption"] = 1
        self.assertEqual(send()["cache"], "miss")
        data["baseline"]["tax_base"] = "labor_only"
        data["baseline"]["candidate"]["capital_tax_rate"] = 0
        self.assertEqual(send()["cache"], "miss")
        self.assertEqual(len(cache.paths), 2)


class Concurrency(unittest.TestCase):
    def test_loopback_duplicate_busy_and_health(self):
        data = request(5)
        started, release = Event(), Event()
        encode = api.encode

        def blocking(req):
            started.set()
            if not release.wait(10):
                raise TimeoutError
            return encode(req)

        with (
            socket.socket() as sock,
            patch.object(api, "encode", side_effect=blocking) as mock,
        ):
            sock.bind(("127.0.0.1", 0))
            url = f"http://127.0.0.1:{sock.getsockname()[1]}/api/"
            server = uvicorn.Server(uvicorn.Config(api.app, log_level="error"))
            thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
            thread.start()

            def call(body):
                req = Request(
                    url + "compare",
                    json.dumps(body).encode(),
                    {"Content-Type": "application/json"},
                )
                with urlopen(req, timeout=12) as response:
                    return response.read()

            try:
                for _ in range(300):
                    if server.started:
                        break
                    time.sleep(0.01)
                with ThreadPoolExecutor(2) as pool:
                    first = pool.submit(call, data)
                    self.assertTrue(started.wait(4))
                    second = pool.submit(call, data)
                    try:
                        for _ in range(300):
                            with api._lock:
                                if any(f.listeners == 2 for f in api._active.values()):
                                    break
                            time.sleep(0.01)
                        for route in ("health", "parameters"):
                            with urlopen(url + route, timeout=3) as resp:
                                self.assertEqual(resp.status, 200)
                        with self.assertRaises(HTTPError) as failure:
                            call(dict(data, seed=18))
                        failure.exception.close()
                        self.assertEqual(failure.exception.code, 429)
                    finally:
                        release.set()
                    self.assertEqual(first.result(), second.result())
                    self.assertEqual(mock.call_count, 1)
            finally:
                release.set()
                server.should_exit = True
                thread.join(8)

    def test_timeout_holds_slot(self):
        started, release = Event(), Event()

        def blocked(req):
            started.set()
            release.wait(5)
            simulation.check_cancelled()
            return b"{}"

        req = Comparison.model_validate(request(5))
        with (
            patch.object(api, "encode", side_effect=blocked),
            patch.object(api, "TIMEOUT_SECONDS", 0.1),
        ):
            try:
                self.assertEqual(asyncio.run(api.execute(req)).status_code, 504)
                self.assertTrue(started.is_set())
                self.assertEqual(asyncio.run(api.execute(req)).status_code, 429)
            finally:
                release.set()
            self.assertTrue(api.slot.acquire(timeout=3))
            api.slot.release()
