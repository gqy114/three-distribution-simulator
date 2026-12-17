# 第三阶段开发报告（进行中）

状态：**待审查**。本文件随提交更新，未完成项明确标注，不把计划写成已完成。

## 1. 基线与分支依赖

| 项 | 值 |
| --- | --- |
| PR #5 基线 | `codex/backend-simulation-core` = `6f6891d` |
| PR #6 分支 | `fix/pr5-pr2-pr3-contradictions-20261215`（前端界面与适配器；本轮更新至 `d9993d8`） |
| PR #7 分支 | `feature/backend-statistics-and-policy-analysis`（后端统计与序列化；基于 PR #5，draft） |
| 第三阶段基线 | PR #7 含 `serialization.py`、`statistics.py`、`grouping.py`、`policy_analysis.py` 与构建产物清理 |
| 修复落点 | 前端修复提交 PR #6，后端 JSON 导出与集成 CI 提交 PR #7；不合并 PR，等待负责人决定顺序 |

PR #7 依赖 PR #5 的后端接口。PR #7 的跨 PR CI 会检出 PR #6 当前分支并执行实际 JSON 适配测试；PR 合并顺序待负责人决定，本阶段不自行合并。

## 2. 修改与新增文件

| 文件 | 类型 | 说明 |
| --- | --- | --- |
| `backend/grouping.py` | 改 | 收入口径白名单，未实现口径拒绝 |
| `backend/simulation.py` | 改 | 年份语义注释 + `first_affected_snapshot()` |
| `backend/serialization.py` | 改 | `wealthBasis`、`grossAssetsWan`、`netWealthWan`、总资产/净财富万元字段、人口可用性字段 |
| `tests/test_backend_phase3.py` | 新增 | P0 后端回归 10 项 |
| `scripts/export_contract_fixture.py` | 新增 | 从前端可读投影生成契约夹具与摘要 |
| `tests/test_contract_fixture.py` | 新增 | 夹具防漂移：摘要与适配器所需字段（3 项） |
| `.gitignore`、`demo/index.html`、`frontend/dist/*` | 改/删索引 | 移出误入库构建产物（本地文件保留） |
| `docs/BACKEND_DATA_CONTRACT.md` | 改 | 新增第三阶段字段说明 |
| `backend/README.md` | 改 | 第三阶段口径与年份说明 |
| `docs/MODEL_ASSUMPTIONS.md` | 新增 | 已确认/未确认口径清单 |
| `docs/BACKEND_PHASE3_REPORT.md` | 新增 | 本文件 |
| PR #6：`frontend/src/domain/backendTimeline.ts`、`DistributionCharts.tsx`、前端测试、`docs/frontend-data-contract.md` | 改/新增 | Metric 单位校验与换算、净财富一致性、人口纺锤 fail-closed、UI 回归测试与真实 JSON 集成用例 |
| PR #7：`scripts/export_contract_fixture.py`、`tests/test_contract_fixture.py`、`.github/workflows/tests.yml` | 改 | 导出正式序列化 JSON，并在 CI 跨 PR 运行 PR #6 适配器集成测试 |

## 3. 各任务状态

| 任务 | 状态 | 证据 |
| --- | --- | --- |
| 1 前后端契约（Metric 对象） | 完成，本地跨 PR 验证通过 | 适配器读取对象，校验单位；CNY 金额换算为万元并保留原始 Metric；正式序列化 JSON 集成模式 49 项全通过 |
| 2 总资产/净财富口径 | 完成 | 快照/组缺少净财富时拒绝适配；蛋糕图金额、占比与总量缩放统一为净财富 |
| 3 人口结构图 | 完成 | 纺锤只按 `populationShare`；缺少人口数/占比时显示不可用，不回退户数 |
| 4 income_measure | 完成 | 白名单 + 类型/空串/缺失测试 |
| 5 年份语义 | 完成（后端测试） | 0/1/15/49/50 边界测试，`first_affected_snapshot` |
| 6 构建产物 | 完成 | `demo/index.html` 与 `frontend/dist/` 已停止跟踪，维护独立演示版 |
| 7 分组异质消费 | 未开始 | 计划见 §6 |
| 8 动态阈值 | 未开始 | 计划见 §6 |
| 9 不平等指标 | 未开始 | 计划见 §6 |
| 10 交互效应 | 未开始 | 计划见 §6 |
| 11 批量实验 | 未开始 | 计划见 §6 |
| 12 实验保存 | 未开始 | 计划见 §6 |
| 13 时点对比 | 未开始 | 计划见 §6 |
| 14 导出 | 未开始 | 计划见 §6 |

## 4. 接口调用示例

```python
from backend.grouping import GroupingConfig, assign_groups
from backend.serialization import build_comparison_payload

config = GroupingConfig("fixed_initial", "annual_income", "each_snapshot")
assignments, targets, actual, deviations = assign_groups(
    households, None, config  # fixed_initial 不需要 incomes
)

payload = build_comparison_payload(
    households, accounts, baseline, policy,
    intervention_year=15, grouping=config,
)
payload["units"]["money"]                     # "wan-yuan"
payload["baseline"][16]["wealthBasis"]        # "net_wealth"
payload["baseline"][16]["groups"][0]["grossAssetsWan"]
payload["baseline"][16]["groups"][0]["netWealthWan"]
payload["baseline"][16]["groups"][0]["populationAvailable"]
```

## 5. 实际测试结果

```text
$ python -B -m unittest discover -s tests
Ran 79 tests
OK
$ python -m compileall -q backend reference tests scripts
(exit 0)
```

前端（pr6 分支，Windows，Node 24 / vitest 5.1.2）：

```text
npm run typecheck                                   → 0
npm run lint                                        → 0
node node_modules/vitest/vitest.mjs run --reporter=dot → 9 files, 48 tests passed, 1 integration test skipped
```

说明：`npm run` 在 Windows shim 下曾出现无输出/退出 126，以上为等价 node 入口，退出码均为 0。
夹具 `frontend/src/domain/__fixtures__/backend-payload.json` 摘要 `9fafa0b8…` 由
`scripts/export_contract_fixture.py` 生成，`tests/test_contract_fixture.py` 锁定同一摘要。

- 新增的单测覆盖实际 serializer 的完整 JSON 结构；前端集成用例在本地未设置跨 PR 输入时按设计跳过。
- `python -m compileall -q backend reference tests scripts`：退出码 0。
- 本地按 CI 流程用 `serialize_comparison()` 生成 2.6 MB 完整 JSON，临时放入 PR #6 前端夹具并运行适配器集成模式：9 个测试文件、49 项全部通过；测试后恢复原投影夹具。
- PR #7 的 `frontend-contract-integration` job 已通过，并与后端 `unittest` 一同通过；[GitHub Actions run](https://github.com/gqy114/three-distribution-simulator/actions/runs/49832792177)。PR #6 的 `unittest` 也已通过（[GitHub Actions run](https://github.com/gqy114/three-distribution-simulator/actions/runs/49832244308)）。

## 6. 剩余任务（下一批）

1. **任务 7**：`backend/consumption.py` 提供 `uniform_fraction` 与 `group_fraction`，
   五组比例显式传入，缺项报错，相等时与原结果逐位一致。
2. **任务 8**：`backend/thresholds.py` 提供固定序列与逐年序列，缺失年度/非递增拒绝，
   并让税额复核与账户核算读取同年实际税档。
3. **任务 9**：`backend/inequality.py` 加权基尼（排序 + 累计权重）、五组收入/财富占比、
   中等收入户数与人口占比、高低收入比、组有效税率、组实际捐赠成本。
4. **任务 10**：`backend/interaction_analysis.py` 四情景（S0/S2/S3/S23）与
   `E_interaction = Z23 − Z2 − Z3 + Z0`，四情景同初值、同账户、同口径。
5. **任务 11**：`backend/experiments.py` 批量实验、唯一 ID、变更参数记录、可复现。
6. **任务 12–14**：实验 JSON 保存/加载（不序列化回调）、实施年份对比、CSV/JSON 导出。

## 7. 未确认参数与风险

- 未确认：2% 收益基数、家庭收入定义、阶层比例与阈值、税档门槛与步长、社保分配与结转、
  λ 与 M、消费函数、图一总量指标（见 `docs/MODEL_ASSUMPTIONS.md`）。
- 风险：PR #7 CI 暂时固定检出 PR #6 分支；两 PR 合并或分支名变化后，需按负责人确定的顺序更新或移除跨 PR job。
- 风险：PR #7 仍为 draft 且基于 PR #5；PR #6/#7 合并安排由负责人统一决定，本阶段不合并。

## 8. PR 链接

- PR #5：https://github.com/gqy114/three-distribution-simulator/pull/5
- PR #6：https://github.com/gqy114/three-distribution-simulator/pull/6
- PR #7：https://github.com/gqy114/three-distribution-simulator/pull/7
