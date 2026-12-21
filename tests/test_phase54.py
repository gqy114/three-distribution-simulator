import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.api import allowed_origins, app
from backend.presets import B2, VERSION, payload
from scripts.phase51_fixtures import make

client = TestClient(app)
url = "/api/compare/preset"
base = {"preset_id": B2, "preset_version": VERSION, "years": 1, "intervention_year": 0}


def request(**kw):
    return client.post(url, json={**base, **kw})


class Classroom(unittest.TestCase):
    def test_origins(self):
        with patch.dict(os.environ, TDS_CORS_ORIGINS="https://school.example"):
            self.assertEqual(allowed_origins(), ["https://school.example"])
        for value in ("*", "https://*.example", "https://x/path", "http://x:*"):
            with (
                patch.dict(os.environ, TDS_CORS_ORIGINS=value),
                self.assertRaises(ValueError),
            ):
                allowed_origins()

    def test_preflight(self):
        for host in ("localhost", "127.0.0.1"):
            for port in (5173, 4173, 4174):
                origin = f"http://{host}:{port}"
                r = client.options(
                    url,
                    headers={
                        "Origin": origin,
                        "Access-Control-Request-Method": "POST",
                        "Access-Control-Request-Headers": "content-type",
                    },
                )
                self.assertEqual(r.status_code, 400 if port == 4174 else 200)
                self.assertEqual(
                    r.headers.get("access-control-allow-origin"),
                    None if port == 4174 else origin,
                )

    def test_422_cors(self):
        origin = "http://localhost:4173"
        r = client.post(url, json={}, headers={"Origin": origin})
        self.assertEqual(r.status_code, 422)
        self.assertEqual(r.headers["access-control-allow-origin"], origin)

    def test_catalog(self):
        response = client.get("/api/presets")
        self.assertEqual(response.status_code, 200)
        for item in response.json():
            with self.subTest(preset=item["preset_id"]):
                sample = payload(item["preset_id"])["households"]
                self.assertIs(type(item["sample_count"]), int)
                self.assertGreater(item["sample_count"], 0)
                self.assertEqual(item["sample_count"], len(sample))
                self.assertEqual(item["household_count"], item["sample_count"])
                self.assertEqual(item["population_count"], sum(h["people"] for h in sample))

    def test_b2_metadata(self):
        items = client.get("/api/presets").json()
        b = next(x for x in items if x["preset_id"] == B2)
        self.assertFalse(b["teacher_confirmed"])
        self.assertEqual(b["population_count"], 7765)
        self.assertEqual(
            b["sample_hash"],
            "c89ad0dfaa4173c7babaa62a2821e249ef71111d4f43231ee34dc99d266c7e16",
        )
        self.assertNotIn("households", b)

    def test_fixture(self):
        for n in (1000, 3000, 5000):
            expected = make("classroom", n, 50)
            expected["policy"] = {}
            self.assertEqual(
                payload("classroom" if n == 3000 else f"classroom_{n}"), expected
            )

    def test_input_boundary(self):
        for kw in [
            {"preset_id": "../b2"},
            {"preset_version": "bad"},
            {"baseline": {}},
            {"households": []},
            {"intervention_year": 2},
            {"years": 51},
            {"output_level": "x"},
        ] + [
            {"policy": p}
            for p in [{"intensity": v} for v in [-1, None, "50", True]]
            + [
                {"rates": [0] * 5},
                {"thresholds": [1] * 4},
                {"candidate": {}},
                {"donation_yuan": 5},
                {"charity": "reserve"},
                {"medical_standard": -1},
                {"strength": 50},
            ]
        ]:
            with self.subTest(kw=kw):
                r = request(**kw)
                self.assertEqual(r.status_code, 422)
                self.assertIn("code", r.json()["error"])

    def test_intensity(self):
        for x in (0, 0.5, 1, 1.5, 2, 50):
            r = request(policy={"intensity": x}).json()
            f = r["intervention"][1]
            b = r["baseline"][1]
            self.assertAlmostEqual(
                f["behavior"]["desiredDonation"]["value"],
                x * b["behavior"]["desiredDonation"]["value"],
                places=5,
            )
            if x == 1:
                self.assertEqual(f, b)
            if x == 50:
                self.assertIn("50倍", r["metadata"]["intensityWarning"])
                self.assertGreater(f["behavior"]["unpaidDonation"]["value"], 0)

    def test_cache_isolation(self):
        a = request(cache=True, policy={"intensity": 0.5}).json()
        b = request(cache=True, policy={"intensity": 2}).json()
        self.assertEqual(a["baseline"], b["baseline"])
        self.assertNotEqual(a["intervention"], b["intervention"])
        self.assertEqual(
            request(cache=True, policy={"intensity": 0.5}).json()["cache"], "hit"
        )
        self.assertEqual(
            request(preset_id="classroom_1000", cache=True).json()["metadata"][
                "householdCount"
            ],
            1000,
        )

    def test_zero_empty(self):
        for case in ("zero", "empty"):
            r = client.post("/api/compare", json=make(case)).json()["baseline"][0]
            if case == "zero":
                self.assertIsNone(r["groups"][0]["wealthShare"])
            else:
                self.assertEqual(r["groups"][0]["households"], 0)

    def test_equivalence(self):
        top = [0.05, 0.1, 0.2, 0.3, 0.4]
        for name, p in [
            ("base", {}),
            ("top", {"rates": top}),
            ("gift", {"intensity": 2}),
            ("secondary", {"rates": top, "medical_standard": 3000}),
            ("joint", {"rates": top, "medical_standard": 3000, "intensity": 2}),
        ]:
            with self.subTest(name=name):
                body = payload(B2)
                body["policy"] = p
                a = client.post("/api/compare", json=body).json()
                b = request(years=50, intervention_year=15, policy=p).json()
                b["metadata"].pop("preset")
                self.assertEqual(len(b["baseline"]), 51)
                self.assertEqual(len(b["funding"]["intervention"]), 50)
                self.assertTrue(a == b, name)

    def test_archived_inputs(self):
        from hashlib import sha256

        from scripts.classroom_b2_candidate import generate

        expected = {
            "base": "4fd015445daf53f0812124474f8697867c8870532bb528a355a318c523451fa6",
            "top": "d8dc370afd158bdccbf488f619d15b036dac89a9a27038d390be81c207da07d1",
            "gift": "e3a0fce418c2a560b0942c2ac92dbeab76d485fd85063fc1a330740ac64ee942",
            "secondary": "35cf89353ba772c62fe6cbe523f994914fa368f0795d71965fd8005f35bab51b",
            "joint": "4ce05d6bf15e013fe05281d4474529f5d25560dcd0dd8c2a77050861964c075b",
        }
        for case, checksum in expected.items():
            self.assertEqual(sha256(generate(case)).hexdigest(), checksum)

    def test_units(self):
        unit = client.get("/api/health").json()["parameterCapabilities"]["intensity"]
        self.assertEqual(unit["unit"], "multiplier")
        self.assertEqual(unit["recommendedRange"], [0, 2])
        self.assertEqual(unit["step"], 0.1)
