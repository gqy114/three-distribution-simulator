import json
import unittest

import numpy as np
from fastapi.testclient import TestClient

from backend.api import app
from backend.b3 import B3, STANDARD, compute, encode_b3, paths_b3
from backend.candidates import Trial, classify, factor, measure, paths
from backend.presets import B2, VERSION


class B3Checks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.q = B3(
            years=4,
            intervention_year=2,
            standard=STANDARD * 1.2,
            policy={"intensity": 2},
            output_level="full",
        )
        cls.b = compute(cls.q)

    def test_same_policy(self):
        r = compute(B3(years=4, intervention_year=1))
        self.assertEqual(r["baseline"], r["intervention"])
        self.assertGreater(r["baseline"][1]["fiscal"]["actual"], 0)

    def test_boundary(self):
        a, b = self.b["baseline"], self.b["intervention"]
        self.assertEqual(a[:3], b[:3])
        self.assertNotEqual(a[3], b[3])
        self.assertIsNone(a[0]["fiscal"])
        self.assertIsNone(a[0]["disposable"])
        for x, y in zip(a, b, strict=True):
            self.assertEqual(x["thresholds"], y["thresholds"])

    def test_weighted_index_and_groups(self):
        a = self.b["baseline"]
        for r in a[1:]:
            self.assertAlmostEqual(
                r["thresholdIndex"], r["disposable"] / a[1]["disposable"]
            )
            self.assertAlmostEqual(sum(g["householdShare"] for g in r["groups"]), 1.0)
            self.assertAlmostEqual(
                sum(
                    g["population"] * (g["disposablePerPerson"] or 0)
                    for g in r["groups"]
                ),
                r["disposable"],
                delta=1e-6,
            )
            self.assertEqual(np.sum(r["matrix"]), 3000)
            self.assertEqual(sum(g["population"] for g in r["initialGroups"]), 7765)

    def test_budget(self):
        for pct in (0.01, 0.05, 0.25):
            r = compute(B3(years=1, intervention_year=0, budget="F1", fraction=pct))
            f = r["intervention"][1]["fiscal"]
            self.assertAlmostEqual(f["budget"], pct * 0.9 * f["tax"])
            self.assertLessEqual(f["actual"], f["budget"])
            self.assertGreaterEqual(f["governmentClosing"], 0)
            self.assertAlmostEqual(
                f["tax"],
                f["actual"]
                + f["governmentClosing"]
                + f["medicalClosing"]
                + f["medicalPayment"],
            )

    def test_switch(self):
        for first in [False, True]:
            r = compute(
                B3(
                    years=2,
                    intervention_year=1,
                    baseline_mig=first,
                    policy_mig=not first,
                )
            )
            self.assertEqual(r["intervention"][1], r["baseline"][1])
            self.assertEqual(r["intervention"][2]["fiscal"]["actual"] > 0, not first)

    def test_reference_and_resources(self):
        q = B3(years=3, intervention_year=1, baseline_mig=False)
        original = paths(
            Trial(preset_id=B2, preset_version=VERSION, years=3, intervention_year=1)
        )[1]
        for x, y in zip(paths_b3(q)[2], original, strict=True):
            np.testing.assert_array_equal(
                x.households.fields["wealth"], y.households.fields["wealth"]
            )
        f = paths_b3(self.q)[3][2].households.fields
        np.testing.assert_array_equal(
            measure(f, 1, "C"),
            f["income"]
            - f["tax"]
            - f["donation"]
            + f["medical"]
            + f["charity"]
            + f["grant"],
        )

    def test_group_only(self):
        for mode in ("G0", "G2C", "G2D", "G3D"):
            r = compute(self.q.model_copy(update={"grouping": mode}))
            for a, b in zip(r["intervention"], self.b["intervention"], strict=True):
                for k in ("netWealth", "income", "consumption", "disposable", "fiscal"):
                    self.assertEqual(a[k], b[k])

    def test_cache_scope(self):
        q = B3(years=1, intervention_year=0, cache=True)
        for delta in [
            {},
            {"standard": 1.0},
            {"grouping": "G2D"},
            {"fraction": 0.01, "budget": "F1"},
            {"output_level": "full"},
        ]:
            cfg = q.model_copy(update=delta)
            a = json.loads(encode_b3(cfg))
            self.assertEqual(a["cacheScope"], "full_response")
            self.assertEqual(a["cache"], "miss")
            self.assertEqual(json.loads(encode_b3(cfg))["cache"], "hit")

    def test_http(self):
        c = TestClient(app)
        meta = c.get("/api/research/presets/b3").json()
        self.assertEqual(meta["preset_id"], "classroom_b3_candidate")
        url = "/api/research/compare/b3"
        for bad in [
            {"years": 1},
            {"fraction": 0.3},
            {"policy": {"intensity": -1}},
            {"preset_id": "wrong"},
        ]:
            self.assertEqual(c.post(url, json=bad).status_code, 422)
        self.assertEqual(
            len(
                c.post(url, json={"years": 0, "intervention_year": 0}).json()[
                    "baseline"
                ]
            ),
            1,
        )

    def test_cut_points_and_family_size(self):
        cuts = np.array([0.0, 1.0, 2.0, 3.0])
        x = np.array([-1.0, 0.0, 1.0, 1.0, 5.0, 1e10])
        np.testing.assert_array_equal(classify(x, cuts), [0, 0, 1, 1, 4, 4])
        np.testing.assert_array_equal(classify(x, cuts), classify(x * 1.2, cuts * 1.2))
        for value, anchor in [(1, 0), (0, 1), (-1, 1)]:
            with self.assertRaises(ValueError):
                factor(value, anchor)
        f = {
            "income": np.array([6.0, 6.0]),
            "tax": 0,
            "donation": 0,
            "medical": 0,
            "charity": 0,
        }
        np.testing.assert_array_equal(measure(f, np.array([2, 3]), "D"), [3.0, 2.0])

    def test_summary_full_match(self):
        small = compute(self.q.model_copy(update={"output_level": "summary"}))
        for path in ["baseline", "intervention"]:
            for a, b in zip(small[path], self.b[path], strict=True):
                self.assertEqual(a, {key: b[key] for key in a})
