import json
import unittest
from dataclasses import replace
from pathlib import Path

from fastapi.testclient import TestClient

from backend.api import app, cache, slot
from backend.simulation import compare, policy_path, simulate
from reference.model import tax
from scripts.phase4_bench import fixture

ROOT = Path(__file__).resolve().parents[1]


class OptimizationTests(unittest.TestCase):
    def test_exact_prefix_and_independent_replay(self):
        h, a, b = fixture(12, 50)
        self.assertEqual(h, fixture(12, 50)[0])
        p = replace(b, intensity=3.0, rates=(0.04, 0.09, 0.21, 0.30, 0.36))
        for n in (0, 1, 15, 49, 50):
            x, y = compare(h, a, b, p, intervention_year=n)
            self.assertEqual(y, policy_path(h, a, b, p, intervention_year=n))
            self.assertEqual(x[:n], y[:n])
            self.assertTrue(all(x[i] is y[i] for i in range(n)))
            self.assertEqual(x, compare(h, a, b, b, intervention_year=n)[1])
            for row in y[-1].households:
                self.assertEqual(
                    row.tax,
                    tax(
                        max(0, row.income - row.donation),
                        (b if n == 50 else p).rates,
                        b.rules.thresholds,
                    ),
                )

    def test_dynamic_knots_and_conservation(self):
        h, a, b = fixture(100, 10)
        schedule = {t: tuple(x * t for x in b.rules.thresholds) for t in range(1, 11)}
        for r in simulate(h, a, replace(b, tax_threshold_schedule=schedule)):
            self.assertLess(abs(r.balance_error), 1e-6)
            for row in r.households:
                self.assertEqual(
                    row.tax,
                    tax(max(0, row.income - row.donation), b.rates, schedule[r.year]),
                )


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        cache.paths.clear()
        self.data = json.loads((ROOT / "examples/phase4-test.json").read_text())
        self.single = {
            k: v
            for k, v in self.data.items()
            if k not in ("policy", "intervention_year")
        }

    def post(self, name, data, expected=200):
        r = self.client.post("/api/" + name, json=data)
        self.assertEqual(r.status_code, expected, r.text[:150])
        json.dumps(r.json(), allow_nan=False)
        return r.json()

    def test_metadata(self):
        self.assertEqual(self.client.get("/api/health").status_code, 200)
        meta = self.client.get("/api/parameters").json()
        self.assertEqual(len(meta["templates"]), 5)
        items = {p["key"]: p for p in meta["parameters"]}
        self.assertTrue(all(p["source"] for p in items.values()))
        self.assertIsNone(items["baseline.thresholds"]["defaultValue"])
        self.assertFalse(items["labor_growth"]["editable"])
        self.assertEqual(items["baseline.rates.4"]["max"], 0.4)

    def test_modes_export_reset(self):
        x = self.post("compare", self.data)
        self.assertEqual(x, self.post("export", dict(self.data, mode="professional")))
        self.assertNotIn("tracking", x)
        d = self.post("compare", dict(self.data, template="reset", policy={}))
        self.assertEqual(d["baseline"], d["intervention"])
        self.assertTrue(all(m["difference"] == 0 for m in d["interpretation"]["items"]))
        for name, changes in [
            ("gift", {"intensity": 2}),
            ("tax", {"rates": [0.05, 0.1, 0.2, 0.3, 0.4]}),
            ("joint", {"rates": [0.05, 0.1, 0.2, 0.3, 0.4], "intensity": 2}),
            ("timing", {"intensity": 2}),
        ]:
            self.post("compare", dict(self.data, template=name, policy=changes))

    def test_zero_and_sensitivity(self):
        self.assertEqual(
            len(self.post("simulate", dict(self.single, years=0))["single"]), 1
        )
        sensitivity = dict(
            self.single,
            baseline={
                "wealth_basis": "net",
                "debt_half_width": 0,
                "tax_schedule": "no_redistribution",
                "intensity": 0,
                "donation_yuan": 0,
                "spending_fraction": 0.5,
                "rates": [0] * 5,
            },
        )
        self.assertEqual(
            self.post("simulate", sensitivity)["single"][1]["tax"]["value"], 0
        )

    def test_aggregate_tracking_and_interpretation(self):
        data = dict(self.data, years=3, track=[str(i) for i in range(5)])
        data["households"][0]["weight"] = 3.0
        x = self.post("compare", data)
        for name in ("baseline", "intervention"):
            for frame in x[name]:
                y = frame["year"]
                wealth = 0
                for h in data["households"]:
                    track = x["tracking"][name][h["id"]][y]
                    wealth += track["netWealth"] * h["weight"]
                    if y:
                        f = track["flows"]
                        self.assertAlmostEqual(
                            f["surplus"],
                            f["income"]
                            - f["tax"]
                            - f["donation"]
                            + f["medical"]
                            + f["charity"]
                            - f["consumption"],
                        )
                    else:
                        self.assertIsNone(track["flows"])
                self.assertAlmostEqual(wealth, frame["totalNetWealth"]["value"])
        change = x["tracking"]["difference"]["0"][1]["flows"]
        text = x["interpretation"]["items"][0]
        self.assertEqual(text["metric"], "low_mean")
        self.assertAlmostEqual(
            text["difference"], change["medical"] + change["charity"]
        )
        self.assertIn("个百分点", [m["unit"] for m in x["interpretation"]["items"]])

    def test_dynamic_identity(self):
        data = dict(
            self.data,
            track=["4"],
            initial_incomes={str(i): 0 for i in range(5)},
            grouping={
                "mode": "fixed_threshold",
                "income_measure": "annual_income",
                "thresholds": [1, 2, 3, 4],
                "tie_method": "lower",
                "update_timing": "each_snapshot",
            },
        )
        x = self.post("compare", data)
        track = x["tracking"]["baseline"]["4"]
        self.assertEqual([r["group"] for r in track], ["low", "high"])
        self.assertEqual(track[1]["flows"]["labor"], data["households"][4]["labor0"])

    def test_cache_key_and_eviction(self):
        d = dict(self.data, cache=True)
        a = self.post("compare", d)
        b = self.post("compare", dict(d, policy={"intensity": 3}))
        self.assertEqual((a["cache"], b["cache"]), ("miss", "hit"))
        self.assertEqual(a["baseline"], b["baseline"])
        self.assertNotEqual(a["intervention"], b["intervention"])
        for override in [
            {"seed": 2},
            {"years": 2},
            {"accounts": dict(self.data["accounts"], medical=2)},
            {"baseline": dict(d["baseline"], donation_yuan=600)},
            {"grouping": dict(d["grouping"], update_timing="initial_only")},
            {"households": d["households"][1:]},
        ]:
            self.assertEqual(self.post("compare", d | override)["cache"], "miss")
        self.assertEqual(len(cache.paths), 2)
        self.assertEqual(self.post("compare", d)["cache"], "miss")

    def test_four_paths_and_batch(self):
        args = dict(self.single, intervention_year=0)
        x = self.post(
            "experiments", dict(args, experiments=[{"id": "a", "changes": {}}])
        )
        self.assertEqual(x["experiments"][0]["id"], "a")
        y = self.post(
            "interaction",
            dict(
                args,
                secondary={"rates": [0.05, 0.10, 0.20, 0.30, 0.40]},
                third={"intensity": 2},
            ),
        )
        self.assertEqual(len(y["years"]), 1)
        self.assertEqual(len(y["interpretation"]), 2)

    def test_rejections(self):
        for override in [
            {"years": 51},
            {"years": -1},
            {"years": True},
            {"intervention_year": 2},
            {"policy": {"rates": [0.05] * 5}},
            {"policy": {"intensity": -1}},
            {"policy": {"thresholds": [3, 2, 1, 0]}},
            {"track": ["missing"]},
            {"grouping": {}},
            {"baseline": {}},
            {"households": []},
            {"households": [dict(self.data["households"][0], weight=0)]},
        ]:
            self.assertIn("error", self.post("compare", self.data | override, 422))
        r = self.client.post(
            "/api/compare",
            content='{"years":NaN}',
            headers={"content-type": "application/json"},
        )
        self.assertEqual(r.status_code, 422)
        self.assertNotIn("Traceback", r.text)

    def test_busy_and_cors(self):
        slot.acquire()
        try:
            self.post("compare", self.data, 429)
            self.assertEqual(self.client.get("/api/health").status_code, 200)
        finally:
            slot.release()
        for origin, expected in (
            ("http://localhost:5173", 200),
            ("https://example.org", 400),
        ):
            r = self.client.options(
                "/api/compare",
                headers={"origin": origin, "access-control-request-method": "POST"},
            )
            self.assertEqual(r.status_code, expected)
