"""前端夹具防漂移：断言 scripts/export_contract_fixture.py 生成的投影与提交摘要一致。

前端夹具位于 PR #6 分支的 `frontend/src/domain/__fixtures__/backend-payload.json`，
由同一脚本生成并提交；本测试保证后端序列化输出变化时能被立即发现，
而不是静默失去与前端夹具的对应关系。
"""

import hashlib
import importlib.util
import json
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _load_script():
    path = ROOT / "scripts" / "export_contract_fixture.py"
    spec = importlib.util.spec_from_file_location("export_contract_fixture", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# 与 pr6 分支 frontend/src/domain/__fixtures__/backend-payload.json 相同的投影文本摘要
# （含末尾换行）。更新夹具时须在同一变更中更新此常量与前端副本。
EXPECTED_DIGEST = "9fafa0b81017d4e472c1d68d5222e6604298a11581ec636403b22a6de0d4abcb"


class ContractFixtureTests(unittest.TestCase):
    def setUp(self):
        self.module = _load_script()

    def test_projected_payload_digest_matches_committed_fixture(self):
        actual = hashlib.sha256(
            (self.module.projected_text() + "\n").encode("utf-8")
        ).hexdigest()
        self.assertEqual(actual, EXPECTED_DIGEST)

    def test_projection_contains_every_field_the_frontend_adapter_reads(self):
        projected = self.module.project(self.module.build_payload())
        self.assertEqual(projected["contractVersion"], "1.0")
        self.assertEqual(projected["units"]["money"], "wan-yuan")
        self.assertEqual(projected["units"]["shares"], "ratio")
        self.assertEqual(len(projected["baseline"]), 51)
        self.assertEqual(len(projected["intervention"]), 51)
        self.assertEqual(projected["baseline"][0], projected["intervention"][0])
        self.assertEqual(projected["baseline"][15], projected["intervention"][15])
        self.assertNotEqual(projected["baseline"][16], projected["intervention"][16])
        for frame in (projected["baseline"][1], projected["intervention"][16]):
            self.assertEqual(frame["wealthBasis"], "net_wealth")
            self.assertEqual(len(frame["groups"]), 5)
            for group in frame["groups"]:
                for key in (
                    "code", "assets", "assetsBasis", "wealthShare", "households",
                    "householdShare", "netWealthWan", "population", "populationShare",
                    "populationAvailable", "populationShareAvailable",
                ):
                    self.assertIn(key, group)
                self.assertEqual(group["assetsBasis"], "gross_assets")
                self.assertEqual(group["savings"]["unit"], "CNY")
                self.assertTrue(group["savings"]["available"])

    def test_full_json_comes_from_the_public_serializer(self):
        payload = json.loads(self.module.serialize_full_payload())
        self.assertIn("funding", payload)
        self.assertIn("policyEffects", payload)
        self.assertIn("charts", payload["baseline"][1])
        savings = payload["baseline"][1]["groups"][0]["savings"]
        self.assertEqual(set(savings), {"value", "unit", "available", "reason"})
        self.assertEqual(savings["unit"], "CNY")

    def test_fixture_file_is_absent_from_this_branch_but_digest_is_pinned(self):
        # 夹具正文只提交在 PR #6 分支；本分支用摘要锁定，避免重复提交 190 KB 文件。
        fixture = ROOT / "tests" / "fixtures" / "backend_payload.json"
        if fixture.exists():
            actual = hashlib.sha256(fixture.read_bytes()).hexdigest()
            self.assertEqual(actual, EXPECTED_DIGEST)


if __name__ == "__main__":
    unittest.main()
